 #============= duas bases===============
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

    # Tratamento
    df_oc['Data'] = pd.to_datetime(df_oc['Data'])
    df_oc['Mes_Ano'] = df_oc['Data'].dt.strftime('%Y-%m') 
    df_oc['Valor_Perda'] = pd.to_numeric(df_oc['Valor_Perda'], errors='coerce').fillna(0)

    # (TOTAL LOJAS) ---
    contexto_zona = df_sp.groupby('Zona_SP')['Filial'].nunique().reset_index(name='Total_Lojas_Zona')

    # --- : PIOR LOJA DO MÊS ---
    ranking = df_oc.groupby(['Zona_SP', 'Mes_Ano', 'Filial']).agg(
        Qtd_Ataques=('Filial', 'count'),
        Prejuizo_Mes=('Valor_Perda', 'sum')
    ).reset_index()

    ranking = ranking.sort_values(['Zona_SP', 'Mes_Ano', 'Qtd_Ataques'], ascending=[True, True, False])
    pior_loja_mes = ranking.groupby(['Zona_SP', 'Mes_Ano']).head(1).reset_index(drop=True)


    relatorio_final = pd.merge(pior_loja_mes, contexto_zona, on='Zona_SP', how='left')
    
    
    relatorio_final['Titulo_Grafico'] = relatorio_final.apply(
        lambda x: f"ZONA {str(x['Zona_SP']).upper()} (Total Lojas: {int(x['Total_Lojas_Zona'])})", axis=1
    )

    # Exportar Excel
    caminho_excel = os.path.join(pasta_rede, 'Relatorio_Mensal_Loja_Critica.xlsx')
    relatorio_final.to_excel(caminho_excel, index=False)
    print(f"[SUCESSO] Excel gerado: {caminho_excel}")

    
    print(">>> 2. Gerando Gráfico Visual...")
    sns.set_style("whitegrid")
    

    g = sns.FacetGrid(relatorio_final, col="Titulo_Grafico", col_wrap=2, height=4, aspect=1.5, sharex=False)
    
    # Hue adicionado para evitar o warning de 'palette'
    g.map_dataframe(sns.barplot, x="Mes_Ano", y="Qtd_Ataques", palette="Reds_r", hue="Mes_Ano", dodge=False)
    
    g.set_titles("{col_name}") # Agora o título é simples, pois o texto já está pronto na coluna
    g.set_axis_labels("Mês", "Ataques na Pior Loja")
    g.set_xticklabels(rotation=45)

    # Lógica de Anotação (Nome da Loja)
    for ax in g.axes.flat:
        if not ax.get_title(): continue 
        
        # Filtra os dados usando o título atual do gráfico
        titulo_atual = ax.get_title()
        dados_grafico = relatorio_final[relatorio_final['Titulo_Grafico'] == titulo_atual]
        
        # Ordena cronologicamente para bater com as barras
        dados_grafico = dados_grafico.sort_values('Mes_Ano')
        
        # Pega as barras desenhadas
        barras = [p for p in ax.patches if p.get_height() > 0]
        
        for i, (idx, row) in enumerate(dados_grafico.iterrows()):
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