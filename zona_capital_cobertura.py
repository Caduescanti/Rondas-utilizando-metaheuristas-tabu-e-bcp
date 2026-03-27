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


pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 

ESTILO_MAPA = 'CartoDB voyager' 
TAMANHO_PINO = 55
COR_PIN_NORMAL = "#00D4FF" 
COR_PIN_ALERTA = "#FF0000" 

CORES_ZONAS = {
    'Sul': "#FA4B4B", 'Leste': "#640404", 'Norte': "#00C8E2", 
    'Oeste': "#08016B", 'Centro': "#378392"
}

# ==========================================================
# 2. FUNÇÕES AUXILIARES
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
    print(">>> 1. Carregando dados...")
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))

    # --- PADRONIZAÇÃO DE COLUNAS (TUDO MINÚSCULO) ---
    df_oc.columns = df_oc.columns.str.strip().str.lower()
    df_sp.columns = df_sp.columns.str.strip().str.lower()
    
    print(f"Colunas Lojas: {list(df_sp.columns)}")

    # Tratamento de valores
    df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)
    df_oc['data'] = pd.to_datetime(df_oc['data'])
    df_oc['mes'] = df_oc['data'].dt.strftime('%Y-%m')

    # --- LIMPEZA PREVENTIVA DE OCORRÊNCIAS ---
    # Removemos colunas conflitantes do arquivo de ocorrências para usar as do Mestre
    cols_to_drop = ['latitude', 'longitude', 'zona_sp', 'bairro', 'endereco']
    for col in cols_to_drop:
        if col in df_oc.columns:
            print(f">>> Removendo '{col}' da base de ocorrências para evitar conflito...")
            df_oc = df_oc.drop(columns=[col])

    # --- FILTRO DE ZONAS VÁLIDAS ---
    zonas_permitidas = ['Sul', 'Leste', 'Norte', 'Oeste', 'Centro']
    
    # Normaliza a coluna zona_sp
    df_sp['zona_sp'] = df_sp['zona_sp'].astype(str).str.strip()
    
    # Filtra apenas as zonas permitidas
    df_sp = df_sp[df_sp['zona_sp'].isin(zonas_permitidas)]
    
    print(f">>> Lojas filtradas (Zonas Válidas): {len(df_sp)}")

    # --- CRUZAMENTO BLINDADO ---
    # Agora só existe uma coluna 'latitude' (a do df_sp), então não haverá conflito
    df_master = pd.merge(df_oc, df_sp, on='filial', how='inner')
    
    print(f">>> Ocorrências processadas: {len(df_master)}")
    
    # Verificação de segurança
    if 'latitude' not in df_master.columns:
        raise KeyError(f"Erro Crítico! Latitude não encontrada. Colunas atuais: {list(df_master.columns)}")

    # --- ANÁLISE KPI ---
    total_lojas = df_sp.groupby('zona_sp')['filial'].nunique().reset_index().rename(columns={'filial': 'total_lojas'})
    
    resumo_crimes = df_master.groupby('zona_sp').agg(
        ocorrencias=('filial', 'count'),
        lojas_afetadas=('filial', 'nunique'),
        perda_total=('valor_perda', 'sum')
    ).reset_index()

    analise = pd.merge(total_lojas, resumo_crimes, on='zona_sp', how='left').fillna(0)
    analise['lambda'] = analise['ocorrencias'] / analise['total_lojas']
    analise['risco_poisson_%'] = (1 - poisson.pmf(0, analise['lambda'])) * 100
    analise = analise.sort_values('perda_total', ascending=False)

    # --- PREPARAR MAPA ---
    # Agrupa ocorrências para o mapa
    mapa_dados = df_master.groupby(['filial', 'zona_sp', 'latitude', 'longitude']).agg({
        'valor_perda': 'sum',
        'data': 'count'
    }).reset_index()

    # Adiciona lojas sem crime (pontos azuis)
    lojas_sem_crime = df_sp[~df_sp['filial'].isin(mapa_dados['filial'])].copy()
    lojas_sem_crime['valor_perda'] = 0
    lojas_sem_crime['data'] = 0
    
    # Seleciona apenas colunas comuns para concatenar
    cols_comuns = ['filial', 'zona_sp', 'latitude', 'longitude', 'valor_perda', 'data']
    df_mapa_final = pd.concat([mapa_dados[cols_comuns], lojas_sem_crime[cols_comuns]])

    # ==========================================================
    # 3. GERANDO MAPA
    # ==========================================================
    print(">>> 2. Gerando Mapa...")
    m = folium.Map(location=[-23.5505, -46.6333], zoom_start=11, tiles=ESTILO_MAPA)

    legenda_html = """
    <div style="position: fixed; bottom: 30px; left: 30px; z-index:9999; font-size:12px; background:white; padding:10px; border-radius:5px; border:1px solid grey;">
        <b>Legenda Mapa</b><br>
        <i style="background:#FF0000; width:10px; height:10px; display:inline-block;"></i> Loja Roubada<br>
        <i style="background:#00D4FF; width:10px; height:10px; display:inline-block;"></i> Loja Segura<br>
    </div>
    """
    m.get_root().html.add_child(Element(legenda_html))

    for zona, cor_f in CORES_ZONAS.items():
        subset = df_mapa_final[df_mapa_final['zona_sp'] == zona]
        if len(subset) >= 3:
            pts = subset[['latitude', 'longitude']].values
            try:
                hull = ConvexHull(pts)
                folium.Polygon(locations=pts[hull.vertices].tolist(), color="#333", weight=1,
                               fill=True, fill_color=cor_f, fill_opacity=0.1, popup=f"Zona {zona}").add_to(m)
            except: pass

    for idx, row in df_mapa_final.iterrows():
        cor = COR_PIN_ALERTA if row['data'] > 0 else COR_PIN_NORMAL
        txt = f"<b>Filial: {row['filial']}</b><br>Zona: {row['zona_sp']}<br>Perda: {formatar_moeda(row['valor_perda'])}"
        folium.Marker(location=[row['latitude'], row['longitude']], popup=folium.Popup(txt, max_width=200),
                      icon=gerar_marker_customizado(cor, TAMANHO_PINO)).add_to(m)

    m.save(os.path.join(pasta_rede, 'Widget_Mapa_Master.html'))

    # ==========================================================
    # 4. GRÁFICOS
    # ==========================================================
    print(">>> 3. Gerando Gráficos...")
    sns.set_style("whitegrid")

    # G1
    fig1, ax1 = plt.subplots(figsize=(8, 4))
    sns.barplot(data=analise, x='zona_sp', y='perda_total', palette='Reds_r', ax=ax1)
    ax1.set_title("Prejuízo Total por Zona")
    img_finan = fig_to_base64(fig1)
    plt.close()

    # G2
    tendencia = df_master.groupby('mes')['valor_perda'].sum().reset_index()
    fig2, ax2 = plt.subplots(figsize=(8, 4))
    sns.lineplot(data=tendencia, x='mes', y='valor_perda', marker='o', color='red', ax=ax2)
    ax2.set_title("Evolução Mensal")
    ax2.tick_params(axis='x', rotation=45)
    img_mensal = fig_to_base64(fig2)
    plt.close()

    # G3
    fig3, ax3 = plt.subplots(figsize=(8, 4))
    sns.barplot(data=analise, x='zona_sp', y='risco_poisson_%', palette='Blues_r', ax=ax3)
    ax3.set_title("Risco Poisson (%)")
    ax3.set_ylim(0, 100)
    img_poisson = fig_to_base64(fig3)
    plt.close()

    # G4
    fig4, ax4 = plt.subplots(figsize=(8, 4))
    x = np.arange(len(analise['zona_sp']))
    width = 0.35
    ax4.bar(x - width/2, analise['total_lojas'], width, label='Total', color='#00D4FF')
    ax4.bar(x + width/2, analise['lojas_afetadas'], width, label='Afetadas', color='#FF0000')
    ax4.set_xticks(x); ax4.set_xticklabels(analise['zona_sp'])
    ax4.set_title("Cobertura de Lojas")
    ax4.legend()
    img_cob = fig_to_base64(fig4)
    plt.close()

    # ==========================================================
    # 5. DASHBOARD
    # ==========================================================
    print(">>> 4. Montando HTML...")
    
    ranking = df_master.groupby(['zona_sp', 'filial'])['valor_perda'].sum().reset_index()
    top5 = ranking.sort_values(['zona_sp', 'valor_perda'], ascending=[True, False]).groupby('zona_sp').head(5)
    
    html = f"""
    <!DOCTYPE html>
    <html lang="pt-br">
    <head>
        <meta charset="UTF-8">
        <title>CAPITAS SP: Situaçao de Lojas 2025</title>
        <style>
            body {{ font-family: 'Segoe UI', sans-serif; background: #eaeff2; padding: 20px; }}
            .header {{ background: #102a43; color: white; padding: 20px; border-radius: 8px; text-align: center; margin-bottom: 20px; }}
            .kpi-row {{ display: flex; justify-content: space-between; margin-bottom: 20px; }}
            .kpi-card {{ background: white; width: 32%; padding: 20px; border-radius: 8px; text-align: center; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }}
            .kpi-val {{ font-size: 28px; font-weight: bold; color: #333; }}
            .map-box {{ background: white; padding: 5px; border-radius: 8px; height: 600px; margin-bottom: 20px; }}
            iframe {{ width: 100%; height: 100%; border: none; }}
            .charts-grid {{ display: flex; flex-wrap: wrap; justify-content: space-between; }}
            .chart-card {{ width: 49%; background: white; padding: 10px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }}
            .zone-section {{ display: flex; flex-wrap: wrap; justify-content: space-between; }}
            .zone-box {{ width: 32%; background: white; padding: 15px; border-radius: 8px; margin-bottom: 20px; border-top: 5px solid #102a43; }}
            table {{ width: 100%; font-size: 13px; border-collapse: collapse; }}
            td {{ padding: 5px; border-bottom: 1px dashed #ddd; }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>CAPITAIS SP: Ocorrencia de Lojas 2025</h1>
            <p>Zonas Válidas (Sul, Leste, Norte, Oeste, Centro)</p>
        </div>

        <div class="kpi-row">
            <div class="kpi-card">
                <div>Prejuízo Total (Filtrado)</div>
                <div class="kpi-val" style="color:#e30613;">{formatar_moeda(analise['perda_total'].sum())}</div>
            </div>
            <div class="kpi-card">
                <div>Ocorrências Válidas</div>
                <div class="kpi-val">{len(df_master)}</div>
            </div>
            <div class="kpi-card">
                <div>Zona Crítica</div>
                <div class="kpi-val" style="color:#102a43;">{analise.iloc[0]['zona_sp']}</div>
            </div>
        </div>

        <div class="map-box">
            <iframe src="Widget_Mapa_Master.html"></iframe>
        </div>

        <h2 style="color:#102a43;">Análise Gráfica</h2>
        <div class="charts-grid">
            <div class="chart-card"><img src="data:image/png;base64,{img_finan}" width="100%"></div>
            <div class="chart-card"><img src="data:image/png;base64,{img_mensal}" width="100%"></div>
            <div class="chart-card"><img src="data:image/png;base64,{img_poisson}" width="100%"></div>
            <div class="chart-card"><img src="data:image/png;base64,{img_cob}" width="100%"></div>
        </div>

        <h2 style="color:#102a43;"> Top 5 Filiais Críticas</h2>
        <div class="zone-section">
    """
    
    for zona in top5['zona_sp'].unique():
        dados = top5[top5['zona_sp'] == zona]
        html += f"""
            <div class="zone-box">
                <h3 style="margin-top:0; color:#102a43;">Zona {zona}</h3>
                <table>
        """
        for _, row in dados.iterrows():
            html += f"<tr><td>{row['filial']}</td><td style='text-align:right; color:#e30613; font-weight:bold;'>{formatar_moeda(row['valor_perda'])}</td></tr>"
        html += "</table></div>"

    html += """
        </div>
        <div style="text-align:center; color:#999; margin-top:20px;">2025</div>
    </body>
    </html>
    """

    with open(os.path.join(pasta_rede, 'Dashboard_Master_2025.html'), 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"\n[SUCESSO] Dashboard salvo em: {os.path.join(pasta_rede, 'CAPITAS SP: Situaçao de Lojas 2025.html')}")

except Exception as e:
    print(f"\n[ERRO CRÍTICO]: {e}")
#================================================================================================================