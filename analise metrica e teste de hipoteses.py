import pandas as pd
import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.metrics import silhouette_score
from scipy.stats import ttest_ind
import os


pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 

print("Preparando Dados para Validação Estatística")
try:
    try:
        df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
        df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))
    except:
        df_oc = pd.read_csv('Base_Ocorrencias_2025_Final.xlsx ')
        df_sp = pd.read_csv('SP_atualizado_com_Zonas.xlsx ')

    df_oc.columns = df_oc.columns.str.strip().str.lower()
    df_sp.columns = df_sp.columns.str.strip().str.lower()
    
    df_sp.loc[df_sp['filial'] == 474, 'latitude'] = -23.53955
    df_sp.loc[df_sp['filial'] == 474, 'longitude'] = -46.45515

    df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)
    
    cols_drop = ['latitude', 'longitude', 'zona_sp', 'tipo_loja', 'bairro', 'endereco']
    df_oc = df_oc.drop(columns=[c for c in cols_drop if c in df_oc.columns])
    df_sp = df_sp[df_sp['zona_sp'].isin(['Sul', 'Leste', 'Norte', 'Oeste', 'Centro'])]

    df_master = pd.merge(df_oc, df_sp, on='filial', how='inner')

    lojas_atacadas = df_master.groupby(['filial', 'latitude', 'longitude', 'zona_sp']).agg({
        'valor_perda': 'sum', 'data': 'count'
    }).reset_index()

    coords = np.radians(lojas_atacadas[['latitude', 'longitude']].values)

 
    print(">>> 2. Testando Modelos DBSCAN (Análise de Silhueta)...\n")
    
    raios_teste_km = [ 3.0, 5.0]
    mins_teste = [2, 3, 4]
    
    melhor_silhueta = -1
    melhor_modelo = None
    resultados_silhueta = []

    for raio in raios_teste_km:
        for m in mins_teste:
            epsilon = raio / 6371.0
            db = DBSCAN(eps=epsilon, min_samples=m, algorithm='ball_tree', metric='haversine').fit(coords)
            labels = db.labels_
            
            # A Silhueta só pode ser calculada se houver pelo menos 1 cluster além do ruído (-1)
            # E não pode ser apenas 1 cluster gigante engolindo tudo.
            if len(set(labels)) > 1 and sum(labels != -1) > 0:
                # Calcula a silhueta APENAS para os pontos que formaram clusters (ignorando ruído)
                # Na roteirização, o ruído será tratado como exceção.
                idx_clusters = labels != -1
                if len(set(labels[idx_clusters])) > 1:
                    score = silhouette_score(coords[idx_clusters], labels[idx_clusters], metric='haversine')
                else:
                    score = 0 # Apenas 1 cluster gerado
            else:
                score = -1
                
            resultados_silhueta.append({'Raio (km)': raio, 'Min Lojas': m, 'Clusters': len(set(labels)) - (1 if -1 in labels else 0), 'Silhueta': score})
            
            if score > melhor_silhueta:
                melhor_silhueta = score
                melhor_modelo = {'raio': raio, 'min': m, 'labels': labels}

    df_resultados = pd.DataFrame(resultados_silhueta).sort_values(by='Silhueta', ascending=False)
    print("--- RANKING DE CLUSTERIZAÇÃO PARA OTIMIZAÇÃO (BUSCA TABU) ---")
    print(df_resultados.to_string(index=False))
    print(f"\n[VENCEDOR] Melhor formação para roteirizar: Raio de {melhor_modelo['raio']}km com mínimo de {melhor_modelo['min']} lojas (Silhueta: {melhor_silhueta:.3f})")

    # ==========================================================
    # 3. TESTE DE HIPÓTESES (TESTE T DE STUDENT)
    # ==========================================================
    print("\n>>> 3. Teste de Hipótese Estatística...\n")
    
    # Aplica o melhor modelo encontrado na base
    lojas_atacadas['cluster'] = melhor_modelo['labels']
    
    # Separa os grupos
    grupo_hotspot = lojas_atacadas[lojas_atacadas['cluster'] >= 0]['valor_perda']
    grupo_isolado = lojas_atacadas[lojas_atacadas['cluster'] == -1]['valor_perda']
    
    media_hotspot = grupo_hotspot.mean()
    media_isolado = grupo_isolado.mean()
    
    print(f"Média de Prejuízo em Lojas de HOTSPOT: R$ {media_hotspot:,.2f}")
    print(f"Média de Prejuízo em Lojas ISOLADAS: R$ {media_isolado:,.2f}")
    
    # Roda o Teste T
    # Hipótese Nula (H0): Não há diferença de prejuízo entre as lojas.
    # Hipótese Alternativa (H1): Lojas em Hotspots têm prejuízos estatisticamente diferentes.
    stat, p_valor = ttest_ind(grupo_hotspot, grupo_isolado, equal_var=False)
    
    print(f"\nResultado do Teste T (p-valor): {p_valor:.4f}")
    
    if p_valor < 0.05:
        print("[CONCLUSÃO ESTATÍSTICA] PROVADO! Com 95% de confiança, estar em um Hotspot muda significativamente o valor do prejuízo.")
        if media_hotspot > media_isolado:
            print("-> Justificativa para o Algoritmo: A Busca Tabu DEVE priorizar viaturas dentro dos clusters, pois o prejuízo lá é estatisticamente maior.")
    else:
        print("[CONCLUSÃO ESTATÍSTICA] NÃO HÁ DIFERENÇA ESTATÍSTICA SIGNIFICATIVA.")
        print("-> Justificativa para o Algoritmo: O valor roubado é parecido. A otimização do BCP deve focar puramente em minimizar a distância (combustível), e não apenas no valor do cluster.")

except Exception as e:
    print(f"Erro na execução: {e}")