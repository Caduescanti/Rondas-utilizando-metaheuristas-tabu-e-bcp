import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
import os


pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_lojas = 'SP_atualizado_com_Zonas.xlsx' 

try:
    print(">>> 1. Carregando e Cruzando as Bases...")
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_lojas))

    # Tratamento inicial
    df_oc['Valor_Perda'] = pd.to_numeric(df_oc['Valor_Perda'], errors='coerce').fillna(0)
    df_oc['Data'] = pd.to_datetime(df_oc['Data'])

    # --- CRUZAMENTO (MERGE) ---
    # Trazemos a "Zona_SP" correta do arquivo de lojas para dentro das ocorrências
    # Se a ocorrência já tinha zona, vamos priorizar a do cadastro mestre (df_sp)
    if 'Zona_SP' in df_oc.columns:
        df_oc = df_oc.drop(columns=['Zona_SP']) # Remove a zona antiga para não duplicar
        
    df_analise = pd.merge(df_oc, df_sp[['Filial', 'Zona_SP']], on='Filial', how='left')
    
    # Preenche zonas não encontradas com 'Outros'
    df_analise['Zona_SP'] = df_analise['Zona_SP'].fillna('Outros')

    print(">>> Bases cruzadas com sucesso!")

    # ==========================================================
    # 2. ANÁLISE DE PARETO (80/20) - CONCENTRAÇÃO
    # ==========================================================
    print(">>> 2. Gerando Curva de Pareto...")
    
    pareto = df_analise.groupby('Filial')['Valor_Perda'].sum().reset_index()
    pareto = pareto.sort_values('Valor_Perda', ascending=False)
    
    pareto['Acumulado'] = pareto['Valor_Perda'].cumsum()
    pareto['Total_Geral'] = pareto['Valor_Perda'].sum()
    pareto['%_Acumulado'] = (pareto['Acumulado'] / pareto['Total_Geral']) * 100
    
    # Corte de 80%
    corte_80 = pareto[pareto['%_Acumulado'] <= 80]
    qtd_critica = len(corte_80)
    
    # Gráfico Pareto
    plt.figure(figsize=(10, 6))
    sns.set_style("whitegrid")
    sns.lineplot(data=pareto.reset_index(drop=True), x=pareto.reset_index(drop=True).index, y='%_Acumulado', color='red', linewidth=2.5)
    plt.axhline(80, color='grey', linestyle='--', label='Corte 80%')
    plt.axvline(qtd_critica, color='grey', linestyle='--', label=f'{qtd_critica} Lojas Críticas')
    
    plt.title(f'Pareto de Risco: {qtd_critica} lojas causam 80% do Prejuízo', fontsize=12, fontweight='bold')
    plt.xlabel('Quantidade de Lojas')
    plt.ylabel('% do Prejuízo Total')
    plt.legend()
    plt.fill_between(pareto.reset_index(drop=True).index, 0, pareto['%_Acumulado'], color='red', alpha=0.1)
    
    plt.savefig(os.path.join(pasta_rede, 'Grafico_Pareto_Consolidado.png'))
    plt.close()

    # ==========================================================
    # 3. MATRIZ DE RISCO (FREQUÊNCIA x SEVERIDADE)
    # ==========================================================
    print(">>> 3. Gerando Matriz de Risco...")
    
    matriz = df_analise.groupby(['Zona_SP', 'Filial']).agg(
        Frequencia=('Filial', 'count'),
        Severidade_Media=('Valor_Perda', 'mean'),
        Perda_Total=('Valor_Perda', 'sum')
    ).reset_index()
    
    plt.figure(figsize=(10, 6))
    # Scatter plot onde o tamanho da bolinha é o prejuízo total
    sns.scatterplot(data=matriz, x='Frequencia', y='Severidade_Media', 
                    hue='Zona_SP', size='Perda_Total', sizes=(50, 500), alpha=0.7, palette='viridis')
    
    # Linhas de Média (Quadrantes)
    plt.axvline(matriz['Frequencia'].mean(), color='red', linestyle=':', label='Média Freq')
    plt.axhline(matriz['Severidade_Media'].mean(), color='red', linestyle=':', label='Média Severidade')
    
    plt.title('Matriz de Risco: Quem rouba mais vs. Quem rouba mais caro?')
    plt.xlabel('Qtd Assaltos (Frequência)')
    plt.ylabel('Valor Médio por Assalto (Severidade)')
    plt.legend(bbox_to_anchor=(1.05, 1), loc='upper left')
    plt.tight_layout()
    
    plt.savefig(os.path.join(pasta_rede, 'Grafico_Matriz_Risco_Consolidado.png'))
    plt.close()

    # ==========================================================
    # 4. MTBI (RITMO DO CRIME POR ZONA)
    # ==========================================================
    print(">>> 4. Calculando MTBI (Ritmo)...")
    
    mtbi_list = []
    
    for zona in df_analise['Zona_SP'].unique():
        # Pega datas, remove duplicadas (se houver mais de um crime no mesmo dia, conta como 1 incidente de dia)
        datas = df_analise[df_analise['Zona_SP'] == zona]['Data'].dt.date.sort_values().unique()
        
        if len(datas) > 1:
            # Diferença entre dias
            diffs = pd.Series(datas).diff().dt.days.dropna()
            media_dias = diffs.mean()
            mtbi_list.append({'Zona': zona, 'MTBI_Dias': media_dias})
        else:
             mtbi_list.append({'Zona': zona, 'MTBI_Dias': 0})

    df_mtbi = pd.DataFrame(mtbi_list).sort_values('MTBI_Dias')

    plt.figure(figsize=(10, 5))
    bar_plot = sns.barplot(data=df_mtbi, x='Zona', y='MTBI_Dias', palette='Blues')
    plt.title('MTBI: A cada quantos dias a zona é atacada?')
    plt.ylabel('Dias entre Crimes (Média)')
    
    for p in bar_plot.patches:
        if p.get_height() > 0:
            bar_plot.annotate(f'{p.get_height():.1f} dias', 
                              (p.get_x() + p.get_width() / 2., p.get_height()), 
                              ha='center', va='bottom', fontweight='bold')
    
    plt.savefig(os.path.join(pasta_rede, 'Grafico_MTBI_Ritmo.png'))
    plt.close()

   
    caminho_excel = os.path.join(pasta_rede, 'Relatorio_Estatistico_Avancado.xlsx')
    with pd.ExcelWriter(caminho_excel) as writer:
        pareto.to_excel(writer, sheet_name='Pareto_80_20', index=False)
        matriz.to_excel(writer, sheet_name='Matriz_Risco', index=False)
        df_mtbi.to_excel(writer, sheet_name='Ritmo_MTBI', index=False)
        
    print(f"\n[SUCESSO] Relatório Avançado salvo em: {caminho_excel}")

except Exception as e:
    print(f"\n[ERRO]: {e}")
 