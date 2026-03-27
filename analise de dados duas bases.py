import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import os

pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_lojas = 'SP_atualizado_com_Zonas.xlsx'  

try:
    print("Carregando e Cruzando as duas bases")
    
    
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_lojas))

    
    df = pd.merge(df_oc, df_sp[['Filial', 'Zona_SP']], on='Filial', how='left')

   
    df['Valor_Perda'] = pd.to_numeric(df['Valor_Perda'], errors='coerce').fillna(0)
    df['Data'] = pd.to_datetime(df['Data'])
    
    # Criar coluna Mês/Ano (String) para exibição e Period para ordenação
    df['Mes_Ano'] = df['Data'].dt.strftime('%m-%Y') 
    df['Periodo'] = df['Data'].dt.to_period('M') # Isso garante que Jan venha antes de Fev


    # Agrupa por Periodo (para ordenar) e Mes_Ano (para exibir)
    resumo_mensal = df.groupby(['Periodo', 'Mes_Ano'])['Valor_Perda'].sum().reset_index()
    
    # Ordenar cronologicamente (Jan - Dez)
    resumo_cronologico = resumo_mensal.sort_values('Periodo')
    
    # Ordenar por Ranking Financeiro (Maior - Menor)
    ranking_prejuizo = resumo_mensal.sort_values('Valor_Perda', ascending=False)

    print("\n" + "="*40)
    print("RANKING: MESES COM MAIOR PREJUÍZO (Consolidado)")
    print("="*40)
    for idx, row in ranking_prejuizo.iterrows():
        print(f"{row['Mes_Ano']}: R$ {row['Valor_Perda']:,.2f}")

   
    plt.figure(figsize=(12, 6))
    sns.set_style("whitegrid")
    
    # CORREÇÃO DO WARNING: Adicionamos hue='Mes_Ano' e legend=False
    # Usamos o resumo_cronologico para o gráfico seguir a linha do tempo
    ax = sns.barplot(
        data=resumo_cronologico, 
        x='Mes_Ano', 
        y='Valor_Perda', 
        palette='Blues_d', 
        hue='Mes_Ano', 
        legend=False
    )
    
    plt.title('Evolução do Prejuízo Mensal - Consolidado 2025', fontsize=14, fontweight='bold')
    plt.xlabel('Mês', fontsize=12)
    plt.ylabel('Prejuízo Total (R$)', fontsize=12)
    plt.xticks(rotation=45)
    

    for p in ax.patches:
        height = p.get_height()
        if height > 0:
            ax.annotate(f'R$ {height:,.0f}',
                        (p.get_x() + p.get_width() / 2., height),
                        ha='center', va='bottom', fontsize=10, fontweight='bold', color='black')

    plt.tight_layout()
    
    # Salvar
    caminho_img = os.path.join(pasta_rede, 'Grafico_Prejuizo_Mensal.png')
    plt.savefig(caminho_img)
    print(f"\n[SUCESSO] Gráfico salvo em: {caminho_img}")
    plt.show()

except Exception as e:
    print(f"\n[ERRO]: {e}")