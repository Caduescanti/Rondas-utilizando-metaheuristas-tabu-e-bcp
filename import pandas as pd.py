import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.stats import poisson
import os

# ==========================================================
# CONFIGURAÇÕES
# ==========================================================
pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
# Se o arquivo de zonas já estiver salvo na rede, use ele. Senão, o código tentará o padrão.
arquivo_lojas = 'SP_atualizado_com_Zonas.xlsx' 

try:
    print("Processando inteligência de dados...")
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    
    # Limpeza básica
    df_oc['Valor_Perda'] = pd.to_numeric(df_oc['Valor_Perda'], errors='coerce').fillna(0)
    
    # ---------------------------------------------------------
    # 1. ANÁLISE ESTATÍSTICA POR ZONA (POISSON E MEDIANA)
    # ---------------------------------------------------------
    analise_zona = df_oc.groupby('Zona_SP').agg(
        Qtd_Lojas_Afetadas=('Filial', 'nunique'),
        Ocorrencias_Totais=('Filial', 'count'),
        Perda_Total=('Valor_Perda', 'sum'),
        Perda_Media=('Valor_Perda', 'mean'),
        Perda_Mediana=('Valor_Perda', 'median'), # Mediana é melhor para ignorar roubos atípicos gigantes
        Maior_Roubo=('Valor_Perda', 'max')
    ).reset_index()

    # Cálculo do Lambda (Taxa média de crimes por loja afetada na zona)
    analise_zona['Lambda_Medio'] = analise_zona['Ocorrencias_Totais'] / analise_zona['Qtd_Lojas_Afetadas']

    # Probabilidade de Reincidência (P(X >= 1))
    # Qual a chance de uma loja afetada ser roubada novamente no mesmo período?
    analise_zona['Prob_Reincidencia_%'] = (1 - poisson.pmf(0, analise_zona['Lambda_Medio'])) * 100
    
    # Formatação
    analise_zona = analise_zona.round(2)
    analise_zona = analise_zona.sort_values('Perda_Total', ascending=False)

    # ---------------------------------------------------------
    # 2. TOP 10 FILIAIS POR ZONA
    # ---------------------------------------------------------
    ranking = df_oc.groupby(['Zona_SP', 'Filial']).agg(
        Perda_Total=('Valor_Perda', 'sum'),
        Qtd_Assaltos=('Filial', 'count')
    ).reset_index()
    
    # Pega as top 10 de cada zona
    top_10 = ranking.sort_values(['Zona_SP', 'Perda_Total'], ascending=[True, False])
    top_10 = top_10.groupby('Zona_SP').head(10)

    # ---------------------------------------------------------
    # 3. GERAÇÃO DE GRÁFICOS
    # ---------------------------------------------------------
    plt.style.use('ggplot')
    
    # Gráfico 1: Perda Total por Zona
    plt.figure(figsize=(10, 6))
    sns.barplot(data=analise_zona, x='Zona_SP', y='Perda_Total', palette='Reds_r')
    plt.title('Perda Financeira Total por Zona (R$)', fontsize=14)
    plt.ylabel('Prejuízo (Milhões)')
    plt.savefig(os.path.join(pasta_rede, 'Grafico_Perda_Zona.png'))
    plt.close()

    # Gráfico 2: Risco de Reincidência (Poisson)
    plt.figure(figsize=(10, 6))
    sns.barplot(data=analise_zona, x='Zona_SP', y='Prob_Reincidencia_%', palette='Blues_r')
    plt.title('Probabilidade de Reincidência (%) - Modelo Poisson', fontsize=14)
    plt.ylabel('Risco (%)')
    plt.ylim(0, 100)
    plt.savefig(os.path.join(pasta_rede, 'Grafico_Risco_Poisson.png'))
    plt.close()

    # ---------------------------------------------------------
    # 4. EXPORTAÇÃO PARA EXCEL
    # ---------------------------------------------------------
    caminho_excel = os.path.join(pasta_rede, 'Relatorio_Estrategico_Seguranca.xlsx')
    
    with pd.ExcelWriter(caminho_excel, engine='openpyxl') as writer:
        analise_zona.to_excel(writer, sheet_name='Diagnostico_Geral', index=False)
        top_10.to_excel(writer, sheet_name='Top_10_Filiais_Criticas', index=False)
        
        # Cria uma aba de template para "Antes x Depois"
        template_comparativo = analise_zona[['Zona_SP', 'Ocorrencias_Totais', 'Perda_Total']].copy()
        template_comparativo.columns = ['Zona', 'ANTES_Ocorrencias', 'ANTES_Perda']
        template_comparativo['DEPOIS_Ocorrencias'] = '' # Espaço para preencher no futuro
        template_comparativo['DEPOIS_Perda'] = ''
        template_comparativo['Reducao_%'] = ''
        template_comparativo.to_excel(writer, sheet_name='Comparativo_Metas', index=False)

    print(f"\n[SUCESSO] Relatório gerado em: {caminho_excel}")
    print(f"[SUCESSO] Gráficos salvos na mesma pasta.")
    
    # Mostra um resumo no console
    print("\n--- RESUMO ESTRATÉGICO ---")
    print(analise_zona[['Zona_SP', 'Perda_Total', 'Perda_Mediana', 'Prob_Reincidencia_%']].head())

except Exception as e:
    print(f"\n[ERRO]: {e}")

 #=======================================================================================
import pandas as pd
import numpy as np
import folium
from folium import DivIcon, Element
from scipy.spatial import ConvexHull
from scipy.stats import poisson
import matplotlib.pyplot as plt
import seaborn as sns
import io
import base64
import os

# ==========================================================
# 1. CONFIGURAÇÕES
# ==========================================================
pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 

ESTILO_MAPA = 'CartoDB voyager' 
TAMANHO_PINO = 55
COR_PIN_NORMAL = "#00D4FF"
COR_PIN_ALERTA = "#FF0000"

CORES_ZONAS = {
    'Sul': "#FA4B4B", 'Leste': "#640404", 'Norte': "#00C8E2", 
    'Oeste': "#08016B", 'Centro': "#378392", 'Outros': "#7EA8CE"
}

# ==========================================================
# 2. FUNÇÕES
# ==========================================================
def gerar_marker_customizado(cor, tamanho):
    svg = f"""<svg width="{tamanho}px" height="{tamanho}px" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
    <path d="M12 2C8.13 2 5 5.13 5 9C5 14.25 12 22 12 22C12 22 19 14.25 19 9C19 5.13 15.87 2 12 2Z" fill="{cor}" stroke="white" stroke-width="1"/>
    <circle cx="12" cy="9" r="3" fill="white"/></svg>"""
    return DivIcon(icon_size=(tamanho, tamanho), icon_anchor=(tamanho/2, tamanho), html=svg)

def fig_to_base64(fig):
    img = io.BytesIO()
    fig.savefig(img, format='png', bbox_inches='tight')
    img.seek(0)
    return base64.b64encode(img.getvalue()).decode()

def formatar_moeda(valor):
    return f"R$ {valor:,.2f}"

try:
    print(">>> Processando dados...")
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))

    df_oc['Valor_Perda'] = pd.to_numeric(df_oc['Valor_Perda'], errors='coerce').fillna(0)
    
    # Análise Geral
    analise_zona = df_oc.groupby('Zona_SP').agg(
        Ocorrencias=('Filial', 'count'),
        Qtd_Lojas=('Filial', 'nunique'),
        Perda_Total=('Valor_Perda', 'sum')
    ).reset_index()
    analise_zona['Lambda'] = analise_zona['Ocorrencias'] / analise_zona['Qtd_Lojas']
    analise_zona['Prob_Risco_%'] = (1 - poisson.pmf(0, analise_zona['Lambda'])) * 100
    analise_zona = analise_zona.sort_values('Perda_Total', ascending=False)
    
    # --- CÁLCULO DO TOP 5 POR ZONA (NOVO) ---
    ranking = df_oc.groupby(['Zona_SP', 'Filial'])['Valor_Perda'].sum().reset_index()
    top5_por_zona = ranking.sort_values(['Zona_SP', 'Valor_Perda'], ascending=[True, False])
    top5_por_zona = top5_por_zona.groupby('Zona_SP').head(5)

    # ==========================================================
    # 3. GERANDO MAPA
    # ==========================================================
    print(">>> Gerando Mapa...")
    resumo_crimes = df_oc.groupby('Filial').agg({'Valor_Perda': 'sum', 'Data': 'count'}).reset_index()
    df_mapa = pd.merge(df_sp, resumo_crimes, on='Filial', how='left').fillna(0)
    col_zona = 'Zona_SP' if 'Zona_SP' in df_mapa.columns else 'Regiao'
    df_mapa['Zona_Final'] = df_mapa[col_zona].replace(0, 'Outros').fillna('Outros')

    m = folium.Map(location=[-23.5505, -46.6333], zoom_start=11, tiles=ESTILO_MAPA)

    # Legenda Fixa
    legenda_html = """
    <div style="position: fixed; bottom: 30px; left: 30px; z-index:9999; font-size:13px; 
    background-color: white; padding: 10px; border-radius: 5px; border: 1px solid grey;">
        <b>Legenda Zonas</b><br>
    """
    for zona, cor in CORES_ZONAS.items():
        legenda_html += f'<i style="background:{cor}; width:10px; height:10px; display:inline-block; border-radius:50%;"></i> {zona}<br>'
    legenda_html += "</div>"
    m.get_root().html.add_child(Element(legenda_html))

    # Desenho Zonas
    for zona, cor_f in CORES_ZONAS.items():
        subset = df_mapa[df_mapa['Zona_Final'] == zona]
        if len(subset) >= 3:
            pts = subset[['latitude', 'longitude']].values
            try:
                hull = ConvexHull(pts)
                folium.Polygon(locations=pts[hull.vertices].tolist(), color="#333", weight=1,
                               fill=True, fill_color=cor_f, fill_opacity=0.1, popup=f"Zona {zona}").add_to(m)
            except: pass

    # Pinos
    for idx, row in df_mapa.iterrows():
        cor = COR_PIN_ALERTA if row['Data'] > 0 else COR_PIN_NORMAL 
        txt = f"<b>Filial: {row['Filial']}</b><br>Perda: {formatar_moeda(row['Valor_Perda'])}"
        folium.Marker(location=[row['latitude'], row['longitude']],
                      popup=folium.Popup(txt, max_width=200),
                      icon=gerar_marker_customizado(cor, TAMANHO_PINO)).add_to(m)

    m.save(os.path.join(pasta_rede, 'Widget_Mapa.html'))

    # ==========================================================
    # 4. GRÁFICOS
    # ==========================================================
    print(">>> Gerando Gráficos...")
    sns.set_style("whitegrid")
    
    fig1, ax1 = plt.subplots(figsize=(10, 4))
    sns.barplot(data=analise_zona, x='Zona_SP', y='Perda_Total', palette='Reds_r', ax=ax1)
    ax1.set_title("Prejuízo por Zona")
    img_perda = fig_to_base64(fig1)
    plt.close()

    fig2, ax2 = plt.subplots(figsize=(10, 4))
    sns.barplot(data=analise_zona, x='Zona_SP', y='Prob_Risco_%', palette='Blues_r', ax=ax2)
    ax2.set_title("Risco Poisson (%)")
    ax2.set_ylim(0, 110)
    for p in ax2.patches:
        ax2.annotate(f'{p.get_height():.0f}%', (p.get_x() + p.get_width() / 2., p.get_height()), 
                     ha = 'center', va = 'bottom')
    img_risco = fig_to_base64(fig2)
    plt.close()

    # ==========================================================
    # 5. DASHBOARD FINAL COM TOP 5 POR ZONA
    # ==========================================================
    print(">>> Montando Dashboard...")
    
    html = f"""
    <!DOCTYPE html>
    <html lang="pt-br">
    <head>
        <meta charset="UTF-8">
        <title>Dashboard Segurança 2025</title>
        <style>
            body {{ font-family: 'Segoe UI', sans-serif; background: #f4f4f9; padding: 20px; }}
            .header {{ background: #005991; color: white; padding: 15px; border-radius: 8px; text-align: center; margin-bottom: 20px; }}
            .map-container {{ background: white; padding: 10px; border-radius: 8px; height: 600px; margin-bottom: 20px; }}
            iframe {{ width: 100%; height: 100%; border: none; }}
            .charts {{ display: flex; justify-content: space-between; margin-bottom: 20px; }}
            .chart-box {{ width: 49%; background: white; padding: 10px; border-radius: 8px; }}
            .zones-container {{ display: flex; flex-wrap: wrap; justify-content: space-between; }}
            .zone-card {{ width: 32%; background: white; padding: 15px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }}
            .zone-title {{ font-weight: bold; color: #005991; border-bottom: 2px solid #eee; padding-bottom: 5px; margin-bottom: 10px; }}
            table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
            td {{ padding: 6px; border-bottom: 1px solid #eee; }}
            .money {{ color: #e30613; font-weight: bold; text-align: right; }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>PAINEL ESTRATÉGICO DE RONDAS</h1>
            <p>Zona Mais Crítica: {analise_zona.iloc[0]['Zona_SP']} | Perda Total: {formatar_moeda(df_oc['Valor_Perda'].sum())}</p>
        </div>

        <div class="map-container">
            <iframe src="Widget_Mapa.html"></iframe>
        </div>

        <div class="charts">
            <div class="chart-box"><img src="data:image/png;base64,{img_perda}" width="100%"></div>
            <div class="chart-box"><img src="data:image/png;base64,{img_risco}" width="100%"></div>
        </div>

        <h2 style="color: #005991; margin-bottom: 15px;">🚨 TOP 5 FILIAIS CRÍTICAS POR ZONA</h2>
        <div class="zones-container">
    """
    
    # GERA UMA TABELA SEPARADA PARA CADA ZONA
    for zona in top5_por_zona['Zona_SP'].unique():
        dados_zona = top5_por_zona[top5_por_zona['Zona_SP'] == zona]
        risco_zona = analise_zona[analise_zona['Zona_SP'] == zona]['Prob_Risco_%'].values[0]
        
        html += f"""
            <div class="zone-card">
                <div class="zone-title">ZONA {zona.upper()} (Risco: {risco_zona:.0f}%)</div>
                <table>
                    <tbody>
        """
        for _, row in dados_zona.iterrows():
            html += f"<tr><td>{row['Filial']}</td><td class='money'>{formatar_moeda(row['Valor_Perda'])}</td></tr>"
        
        html += """
                    </tbody>
                </table>
            </div>
        """

    html += """
        </div>
        <div style="text-align:center; color:#888; margin-top:20px;">Gerado automaticamente - 2025</div>
    </body>
    </html>
    """

    with open(os.path.join(pasta_rede, 'Dashboard_Completo_Final.html'), 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"\n[SUCESSO] Dashboard salvo em: {os.path.join(pasta_rede, 'Dashboard_Completo_Final.html')}")

except Exception as e:
    print(f"\n[ERRO]: {e}")
#===========================================
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import os

# ==========================================================
# 1. CONFIGURAÇÕES
# ==========================================================
pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 

try:
    print(">>> 1. Cruzando bases para Contexto...")
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))

    # Tratamento
    df_oc['Data'] = pd.to_datetime(df_oc['Data'])
    df_oc['Mes_Ano'] = df_oc['Data'].dt.strftime('%Y-%m') 
    df_oc['Valor_Perda'] = pd.to_numeric(df_oc['Valor_Perda'], errors='coerce').fillna(0)

    # --- PASSO 1: DESCOBRIR O TOTAL DE LOJAS POR ZONA ---
    contexto_zona = df_sp.groupby('Zona_SP')['Filial'].nunique().reset_index(name='Total_Lojas_Zona')

    # --- PASSO 2: IDENTIFICAR A PIOR LOJA DE CADA MÊS ---
    ranking = df_oc.groupby(['Zona_SP', 'Mes_Ano', 'Filial']).agg(
        Qtd_Ataques=('Filial', 'count'),
        Prejuizo_Mes=('Valor_Perda', 'sum')
    ).reset_index()

    # Ordena e pega a #1 de cada grupo
    ranking = ranking.sort_values(['Zona_SP', 'Mes_Ano', 'Qtd_Ataques'], ascending=[True, True, False])
    pior_loja_mes = ranking.groupby(['Zona_SP', 'Mes_Ano']).head(1).reset_index(drop=True)

    # --- PASSO 3: JUNTAR TUDO E CRIAR NOME COMPOSTO ---
    relatorio_final = pd.merge(pior_loja_mes, contexto_zona, on='Zona_SP', how='left')
    
    # TRUQUE: Criar uma coluna que já tem o texto completo para o título do gráfico
    relatorio_final['Titulo_Grafico'] = relatorio_final.apply(
        lambda x: f"ZONA {str(x['Zona_SP']).upper()} (Total Lojas: {int(x['Total_Lojas_Zona'])})", axis=1
    )

    # Exportar Excel
    caminho_excel = os.path.join(pasta_rede, 'Relatorio_Mensal_Loja_Critica.xlsx')
    relatorio_final.to_excel(caminho_excel, index=False)
    print(f"[SUCESSO] Excel gerado: {caminho_excel}")

    # ==========================================================
    # 2. GRÁFICO DE EVOLUÇÃO (FACET GRID CORRIGIDO)
    # ==========================================================
    print(">>> 2. Gerando Gráfico Visual...")
    sns.set_style("whitegrid")
    
    # Agora usamos 'Titulo_Grafico' como a coluna separadora
    g = sns.FacetGrid(relatorio_final, col="Titulo_Grafico", col_wrap=2, height=4, aspect=1.5, sharex=False)
    
    # Plota as barras (Adicionamos hue para evitar warning, mas sem legenda)
    g.map_dataframe(sns.barplot, x="Mes_Ano", y="Qtd_Ataques", palette="Reds_r", hue="Mes_Ano", dodge=False)
    
    # Título simples (já que a coluna já tem o texto completo)
    g.set_titles("{col_name}") 
    g.set_axis_labels("Mês", "Ataques na Pior Loja")
    g.set_xticklabels(rotation=45)

    # Anotação Inteligente: Nome da Loja em cima da barra
    for ax in g.axes.flat:
        if not ax.get_title(): continue # Pula gráficos vazios
        
        # Filtra os dados apenas deste gráfico específico
        titulo_atual = ax.get_title()
        dados_deste_grafico = relatorio_final[relatorio_final['Titulo_Grafico'] == titulo_atual]
        
        # Pega as barras desenhadas (removendo containers vazios do matplotlib)
        barras = [p for p in ax.patches if p.get_height() > 0]
        
        # Garante que temos dados para anotar
        if not dados_deste_grafico.empty:
            # Ordena os dados pela ordem cronológica (eixo X) para bater com as barras
            dados_ordenados = dados_deste_grafico.sort_values('Mes_Ano')
            
            for i, (idx, row) in enumerate(dados_ordenados.iterrows()):
                if i < len(barras):
                    p = barras[i]
                    height = p.get_height()
                    ax.annotate(f"Lj {row['Filial']}\n({int(height)})", 
                                (p.get_x() + p.get_width() / 2., height), 
                                ha='center', va='bottom', fontsize=9, fontweight='bold', color='#333')

    plt.tight_layout()
    caminho_img = os.path.join(pasta_rede, 'Grafico_Critico_Mensal.png')
    plt.savefig(caminho_img)
    print(f"[SUCESSO] Gráfico salvo: {caminho_img}")

except Exception as e:
    print(f"\n[ERRO]: {e}")

  