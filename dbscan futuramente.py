import pandas as pd
import numpy as np
import folium
from folium import Element, FeatureGroup, LayerControl
from scipy.spatial import ConvexHull
from sklearn.cluster import DBSCAN
import os


pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 

CORES_HOTSPOTS = ['#e74c3c', '#9b59b6', '#e67e22', '#f1c40f', '#e84393', '#00cec9', '#d63031', '#6c5ce7']

try:
    print(">>> 1. Preparando Dados Temporais (Mês a Mês)...")
    try:
        df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
        df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))
        caminho_saida = os.path.join(pasta_rede, 'Mapa_DBSCAN_Dinamico.html')
    except:
        df_oc = pd.read_csv('Base_Ocorrencias_2025_Final.xlsx - Sheet1.csv')
        df_sp = pd.read_csv('SP_atualizado_com_Zonas.xlsx - Sheet1.csv')
        caminho_saida = 'Mapa_DBSCAN_Dinamico.html'

    # Padronização de colunas
    df_oc.columns = df_oc.columns.str.strip().str.lower()
    df_sp.columns = df_sp.columns.str.strip().str.lower()
    
    # Tratamento de dados
    df_sp.loc[df_sp['filial'] == 474, 'latitude'] = -23.53955
    df_sp.loc[df_sp['filial'] == 474, 'longitude'] = -46.45515
    df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)
    
    # Extraindo o Mês/Ano para a linha do tempo
    df_oc['data'] = pd.to_datetime(df_oc['data'])
    df_oc['mes_ano'] = df_oc['data'].dt.strftime('%Y-%m') # Formato: 2025-01, 2025-02...
    
    cols_drop = ['latitude', 'longitude', 'zona_sp', 'tipo_loja', 'bairro', 'endereco']
    df_oc = df_oc.drop(columns=[c for c in cols_drop if c in df_oc.columns])
    df_sp = df_sp[df_sp['zona_sp'].isin(['Sul', 'Leste', 'Norte', 'Oeste', 'Centro'])]

    df_master = pd.merge(df_oc, df_sp, on='filial', how='inner')

   
    print(">>> 2. Montando Mapa Base...")
    m = folium.Map(location=[-23.5505, -46.6333], zoom_start=11, tiles='CartoDB positron')

    legenda_html = """
    <div style="position: fixed; bottom: 30px; left: 30px; z-index:9999; font-size:13px; background:white; padding:15px; border-radius:8px; border:2px solid #2c3e50; box-shadow: 2px 2px 5px rgba(0,0,0,0.3);">
        <b style="font-size:15px;">⏳ Evolução Temporal do Crime</b><br><br>
        <i>Use o menu de camadas no canto superior direito<br>para ligar/desligar os meses e ver a quadrilha se mover.</i><br><br>
        <i style="background:gray; width:12px; height:12px; border-radius:50%; display:inline-block;"></i> Loja sem assaltos<br>
        <i style="background:red; width:12px; height:12px; border-radius:50%; display:inline-block;"></i> Assalto Isolado (Mês)<br>
        <i style="background:#e74c3c; width:12px; height:12px; border-radius:50%; display:inline-block;"></i> Hotspot do Mês<br>
    </div>
    """
    m.get_root().html.add_child(Element(legenda_html))

    # Desenha lojas seguras (Fundo)
    todas_lojas_atacadas = df_master['filial'].unique()
    lojas_seguras = df_sp[~df_sp['filial'].isin(todas_lojas_atacadas)]
    for _, row in lojas_seguras.iterrows():
        folium.CircleMarker(
            location=[row['latitude'], row['longitude']],
            radius=3, color='gray', fill=True, fill_color='lightgray', fill_opacity=0.4,
            tooltip=f"Lj {row['filial']} - Pacífica"
        ).add_to(m)

    # ==========================================================
    # 3. RODANDO O DBSCAN PARA CADA MÊS (O "FILME")
    # ==========================================================
    print(">>> 3. Calculando Hotspots Mensais...")
    
    meses_ordenados = sorted(df_master['mes_ano'].unique())
    
    # Parâmetros vencedores do seu teste de silhueta
    raio_km = 3.0 
    epsilon = raio_km / 6371.0 
    min_lojas = 3

    for idx_mes, mes in enumerate(meses_ordenados):
        # Filtra os dados SOMENTE daquele mês
        df_mes = df_master[df_master['mes_ano'] == mes].copy()
        
        # Agrupa para não contar a mesma loja duas vezes no mesmo mês para o cluster
        lojas_mes = df_mes.groupby(['filial', 'latitude', 'longitude', 'nome_fantaisa', 'zona_sp']).agg({
            'valor_perda': 'sum', 'data': 'count'
        }).reset_index()
        
        # Se tiver menos lojas assaltadas no mês do que o mínimo, não forma hotspot
        if len(lojas_mes) < min_lojas:
            lojas_mes['cluster'] = -1
        else:
            coords = np.radians(lojas_mes[['latitude', 'longitude']].values)
            db = DBSCAN(eps=epsilon, min_samples=min_lojas, algorithm='ball_tree', metric='haversine').fit(coords)
            lojas_mes['cluster'] = db.labels_

        # Cria uma "Camada" (FeatureGroup) só para este mês
        # O primeiro mês fica visível, os demais começam ocultos para você ir clicando
        camada_mes = FeatureGroup(name=f"📅 Mês: {mes}", show=(idx_mes == 0))
        
        # Desenha as Manchas desse mês
        clusters_unicos = lojas_mes[lojas_mes['cluster'] >= 0]['cluster'].unique()
        for cluster_id in clusters_unicos:
            # Cor única para o mês para ajudar a diferenciar
            cor_cluster = CORES_HOTSPOTS[idx_mes % len(CORES_HOTSPOTS)]
            subset = lojas_mes[lojas_mes['cluster'] == cluster_id]
            
            if len(subset) >= min_lojas:
                pts = subset[['latitude', 'longitude']].values
                try:
                    hull = ConvexHull(pts)
                    folium.Polygon(
                        locations=pts[hull.vertices].tolist(), 
                        color=cor_cluster, weight=3, fill=True, fill_color=cor_cluster, fill_opacity=0.4, 
                        popup=f"<b>🔥 HOTSPOT DE {mes}</b><br>Lojas atacadas: {len(subset)}"
                    ).add_to(camada_mes)
                except:
                    pass

        # Desenha as Lojas desse mês
        for _, row in lojas_mes.iterrows():
            cid = row['cluster']
            cor_pino = 'red' if cid == -1 else CORES_HOTSPOTS[idx_mes % len(CORES_HOTSPOTS)]
            
            folium.CircleMarker(
                location=[row['latitude'], row['longitude']],
                radius=6, color='white', weight=1, fill=True, fill_color=cor_pino, fill_opacity=1.0,
                popup=f"Filial: {row['filial']} ({mes})<br>Assaltos no mês: {row['data']}<br>Perda: R$ {row['valor_perda']:,.2f}",
            ).add_to(camada_mes)
            
        # Adiciona a camada do mês ao mapa geral
        camada_mes.add_to(m)

    # Adiciona o menu controlador de camadas
    LayerControl(collapsed=False).add_to(m)

    m.save(caminho_saida)
    print(f"\n[SUCESSO] Mapa Dinâmico Temporal salvo em: {caminho_saida}")
    print("-> Abra o mapa, olhe o menu no canto superior direito e brinque ligando e desligando os meses!")

except Exception as e:
    print(f"\n[ERRO]: {e}")