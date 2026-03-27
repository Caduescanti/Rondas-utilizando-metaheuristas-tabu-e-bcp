import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import os

pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 

try:
    print(">>> 1. Cruzando bases para Contexto...")
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))

    df_oc['Data'] = pd.to_datetime(df_oc['Data'])
    df_oc['Mes_Ano'] = df_oc['Data'].dt.strftime('%m-%Y') 
    df_oc['Valor_Perda'] = pd.to_numeric(df_oc['Valor_Perda'], errors='coerce').fillna(0)

 
    contexto_zona = df_sp.groupby('Zona_SP')['Filial'].nunique().reset_index(name='Total_Lojas_Zona')

    # IDENTIFICAR A PIOR LOJA DE CADA MÊS ---
    ranking = df_oc.groupby(['Zona_SP', 'Mes_Ano', 'Filial']).agg(
        Qtd_Ataques=('Filial', 'count'),
        Prejuizo_Mes=('Valor_Perda', 'sum')
    ).reset_index()

    # Ordena e pega a #1 de cada grupo
    ranking = ranking.sort_values(['Zona_SP', 'Mes_Ano', 'Qtd_Ataques'], ascending=[True, True, False])
    pior_loja_mes = ranking.groupby(['Zona_SP', 'Mes_Ano']).head(1).reset_index(drop=True)

    # - JUNTAR TUDO ---
    relatorio_final = pd.merge(pior_loja_mes, contexto_zona, on='Zona_SP', how='left')
    
    # T Criar uma coluna que já tem o texto completo para o título do gráfico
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

  