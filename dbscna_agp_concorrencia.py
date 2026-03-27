import pandas as pd
import numpy as np
import folium
from folium import Element, FeatureGroup, LayerControl
from scipy.spatial import ConvexHull
from sklearn.cluster import DBSCAN
import os

# ==============================================================================
# 1. CONFIGURAÇÕES E CAMINHOS
# ==============================================================================
pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto\Desenho das zonas'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 
arquivo_concorrentes = 'Mapas_Concorrentes.xlsx' 

CORES_HOTSPOTS = ['#e74c3c', "#530307", "#810303", "#cc0707", '#e84393', "#ee045e", '#d63031', '#6c5ce7']

try:
    print(">>> 1. A Preparar Dados Globais (Visão Anual)...")
    try:
        df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
        df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))
        df_conc = pd.read_excel(os.path.join(pasta_rede, arquivo_concorrentes), dtype={'Filial': str})
        caminho_saida = os.path.join(pasta_rede, 'Mapa_DBSCAN_Global_Contagio.html')
    except:
        df_oc = pd.read_csv('Base_Ocorrencias_2025_Final.xlsx - Sheet1.csv')
        df_sp = pd.read_csv('SP_atualizado_com_Zonas.xlsx - Sheet1.csv')
        df_conc = pd.DataFrame() 
        caminho_saida = 'Mapa_DBSCAN_Global_Contagio.html'

    # Padronização de colunas
    df_oc.columns = df_oc.columns.str.strip().str.lower()
    df_sp.columns = df_sp.columns.str.strip().str.lower()
    if not df_conc.empty:
        df_conc.columns = df_conc.columns.str.strip().str.lower()
    
    # Tratamento de dados Pague Menos
    df_sp.loc[df_sp['filial'] == 474, 'latitude'] = -23.53955
    df_sp.loc[df_sp['filial'] == 474, 'longitude'] = -46.45515
    df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)
    
    # Tratamento de coordenadas para concorrentes
    if not df_conc.empty:
        if 'x' in df_conc.columns: df_conc.drop(columns=['x'], inplace=True)
        if 'y' in df_conc.columns: df_conc.drop(columns=['y'], inplace=True)
        for col in ['latitude', 'longitude']:
            if col in df_conc.columns and df_conc[col].dtype == object:
                df_conc[col] = df_conc[col].astype(str).str.replace(',', '.').astype(float)
    
    cols_drop = ['latitude', 'longitude', 'zona_sp', 'tipo_loja', 'bairro', 'endereco']
    df_oc = df_oc.drop(columns=[c for c in cols_drop if c in df_oc.columns])
    df_sp = df_sp[df_sp['zona_sp'].isin(['Sul', 'Leste', 'Norte', 'Oeste', 'Centro'])]

    df_oc['filial'] = df_oc['filial'].astype(str)
    df_sp['filial'] = df_sp['filial'].astype(str)
    
    # MASTER = APENAS PAGUE MENOS
    df_master = pd.merge(df_oc, df_sp, on='filial', how='inner')

    # AGRUPAMENTO GLOBAL (Total do Ano por Filial)
    lojas_agrupadas_ano = df_master.groupby(['filial', 'latitude', 'longitude', 'zona_sp']).agg({
        'valor_perda': 'sum', 
        'data': 'count' # Conta a quantidade total de assaltos no ano
    }).reset_index()
    lojas_agrupadas_ano.rename(columns={'data': 'total_assaltos'}, inplace=True)

    print(">>> 2. A Montar Mapa Base...")
    m = folium.Map(location=[-23.5505, -46.6333], zoom_start=11, tiles='CartoDB positron')

    # ==========================================================
    # CÁLCULO DA REGRA DE NEGÓCIO: Zonas com 2+ assaltos
    # ==========================================================
    ranking_zonas = lojas_agrupadas_ano.groupby('zona_sp')['total_assaltos'].sum().reset_index(name='total')
    ranking_zonas = ranking_zonas[ranking_zonas['total'] >= 2].sort_values(by='total', ascending=False)

    linhas_ranking = ""
    for _, row in ranking_zonas.iterrows():
        linhas_ranking += f"<div style='margin-bottom:8px; font-size:16px;'><b>Zona {row['zona_sp']}:</b> <span style='color:#e74c3c; font-weight:bold;'>{row['total']} ocorrências</span></div>"

    if not linhas_ranking:
        linhas_ranking = "<div style='color:green; font-size:16px;'>Nenhuma zona com 2+ assaltos</div>"

    card_ranking_html = f"""
    <div style="position: fixed; top: 110px; left: 30px; z-index:9999; background:white; padding:20px; border-radius:8px; border:2px solid #e74c3c; box-shadow: 2px 2px 8px rgba(0,0,0,0.3); min-width: 250px; font-family: sans-serif;">
        <h4 style="margin-top:0; margin-bottom:5px; font-size:18px; color:#c0392b; text-align:center;"> Zonas Mais Afetadas</h4>
        <div style="text-align:center; font-size:13px; color:#7f8c8d; margin-bottom:15px; border-bottom: 1px solid #eee; padding-bottom:8px;">(Acumulado Global)</div>
        {linhas_ranking}
    </div>
    """
    m.get_root().html.add_child(Element(card_ranking_html))

    legenda_html = """
    <div style="position: fixed; bottom: 30px; left: 30px; z-index:9999; font-size:15px; background:white; padding:20px; border-radius:8px; border:2px solid #2c3e50; box-shadow: 2px 2px 5px rgba(0,0,0,0.3); min-width: 250px; font-family: sans-serif;">
        <b style="font-size:18px;"> Visão Global do Crime (2025)</b><br><br>
        <i style="background:blue; width:14px; height:14px; border-radius:50%; display:inline-block; margin-bottom:4px;"></i> Loja PM sem assaltos<br>
        <i style="background:red; width:14px; height:14px; border-radius:50%; display:inline-block; margin-bottom:4px;"></i> PM: Assalto Isolado<br>
        <i style="background:#e74c3c; width:14px; height:14px; border-radius:50%; display:inline-block; margin-bottom:4px;"></i> PM: Hotspot Criminal<br>
        <i style="background:#fad390; width:14px; height:14px; border-radius:50%; display:inline-block; border:1px solid #e74c3c; opacity:0.6; margin-bottom:12px;"></i> Zonas de Contágio (3km)<br>
        <b style="font-size:16px;">Concorrência (Apoio Visual)</b><br>
        <i style="background:green; width:12px; height:12px; display:inline-block; margin-top:4px;"></i> RD<br>
        <i style="background:darkslategray; width:12px; height:12px; display:inline-block; margin-top:4px;"></i> DSP<br>
        <i style="background:#f1c40f; width:12px; height:12px; display:inline-block; margin-top:4px;"></i> Ultrafarma<br>
    </div>
    """
    m.get_root().html.add_child(Element(legenda_html))

    # Desenha lojas seguras (Fundo) -> AGORA EM AZUL
    todas_lojas_atacadas = df_master['filial'].unique()
    lojas_seguras = df_sp[~df_sp['filial'].isin(todas_lojas_atacadas)]
    for _, row in lojas_seguras.iterrows():
        folium.CircleMarker(
            location=[row['latitude'], row['longitude']],
            radius=3, color='blue', fill=True, fill_color='blue', fill_opacity=0.6,
            tooltip=f"Lj {row['filial']} - Pacífica"
        ).add_to(m)

    # ==========================================================
    # PLOTANDO AS CONCORRENTES (Figurantes visuais)
    # ==========================================================
    if not df_conc.empty:
        def categorizar_rede_conc(row):
            filial = str(row.get('filial', '')).upper().strip()
            if filial.isdigit(): return 'PM_IGNORAR'
            if 'RDSP' in filial: return 'DSP'
            elif 'RD' in filial: return 'RD'
            else: return 'ULTRAFARMA'

        df_conc['rede_cat'] = df_conc.apply(categorizar_rede_conc, axis=1)
        df_conc = df_conc[df_conc['rede_cat'] != 'PM_IGNORAR']

        camada_conc = FeatureGroup(name="Farmácias Concorrentes", show=True)
        for idx, row in df_conc.iterrows():
            lat_c = row['latitude']
            lon_c = row['longitude']
            filial_c = str(row.get('filial', 'S/N')).upper()
            categoria = row['rede_cat']
            
            if pd.isna(lat_c) or pd.isna(lon_c): continue

            if categoria == 'DSP': cor_pino = 'darkslategray'
            elif categoria == 'RD': cor_pino = 'green'
            else: cor_pino = '#f1c40f'

            folium.RegularPolygonMarker(
                location=[lat_c, lon_c], number_of_sides=4, radius=4, rotation=45,
                color=cor_pino, fill=True, fill_color=cor_pino, fill_opacity=0.8,
                tooltip=f"{categoria}: {filial_c}"
            ).add_to(camada_conc)
        camada_conc.add_to(m)

    # ==========================================================
    # 3. A RODAR O DBSCAN GLOBAL (ACUMULADO DO ANO)
    # ==========================================================
    print(">>> 3. A Calcular Hotspots e Zonas de Contágio Globais...")
    
    raio_km = 3.0 
    epsilon = raio_km / 6371.0 
    min_lojas = 2

    if len(lojas_agrupadas_ano) >= min_lojas:
        coords = np.radians(lojas_agrupadas_ano[['latitude', 'longitude']].values)
        db = DBSCAN(eps=epsilon, min_samples=min_lojas, algorithm='ball_tree', metric='haversine').fit(coords)
        lojas_agrupadas_ano['cluster'] = db.labels_
    else:
        lojas_agrupadas_ano['cluster'] = -1

    camada_hotspots = FeatureGroup(name="🔥 Zonas Criminais (Global)", show=True)
    
    clusters_unicos = lojas_agrupadas_ano[lojas_agrupadas_ano['cluster'] >= 0]['cluster'].unique()
    for cluster_id in clusters_unicos:
        cor_cluster = CORES_HOTSPOTS[int(cluster_id) % len(CORES_HOTSPOTS)]
        subset = lojas_agrupadas_ano[lojas_agrupadas_ano['cluster'] == cluster_id]
        
        if len(subset) >= min_lojas:
            
            # 1. ZONAS DE CONTÁGIO (Polígonos/Clusters)
            for _, row in subset.iterrows():
                folium.Circle(
                    location=[row['latitude'], row['longitude']],
                    radius=3000,
                    color=cor_cluster,
                    weight=1,
                    fill=True,
                    fill_color=cor_cluster,
                    fill_opacity=0.15,
                    tooltip=f"Zona de Contágio Global 3km"
                ).add_to(camada_hotspots)

            # 2. POLÍGONO CENTRAL (ConvexHull)
            pts = subset[['latitude', 'longitude']].values
            try:
                hull = ConvexHull(pts)
                folium.Polygon(
                    locations=pts[hull.vertices].tolist(), 
                    color=cor_cluster, weight=3, fill=True, fill_color=cor_cluster, fill_opacity=0.4, 
                    popup=f"<b>🔥 HOTSPOT GLOBAL</b><br>Lojas PM atacadas: {len(subset)}"
                ).add_to(camada_hotspots)
            except:
                pass

    # Pinos das Lojas PM (Agrupadas e ISOLADAS)
    for _, row in lojas_agrupadas_ano.iterrows():
        cid = row['cluster']
        cor_pino = 'red' if cid == -1 else CORES_HOTSPOTS[int(cid) % len(CORES_HOTSPOTS)]
        
        # === NOVIDADE AQUI: Bolha de Contágio nas Lojas Isoladas ===
        if cid == -1:
            folium.Circle(
                location=[row['latitude'], row['longitude']],
                radius=3000,
                color='red', # Vermelho padrão da loja isolada
                weight=1,
                fill=True,
                fill_color='red',
                fill_opacity=0.10, # Pouquinho mais transparente para diferenciar dos hotspots maiores
                tooltip=f"Zona de Risco (Ataque Isolado 3km)"
            ).add_to(camada_hotspots)
        
        # O pino da loja em si
        folium.CircleMarker(
            location=[row['latitude'], row['longitude']],
            radius=6, color='white', weight=1, fill=True, fill_color=cor_pino, fill_opacity=1.0,
            popup=f"Filial: {row['filial']}<br>Assaltos Totais: {row['total_assaltos']}<br>Perda Acumulada: R$ {row['valor_perda']:,.2f}",
        ).add_to(camada_hotspots)
        
    camada_hotspots.add_to(m)
    LayerControl(collapsed=False).add_to(m)

    m.save(caminho_saida)
    print(f"\n[SUCESSO] Mapa Global DBSCAN gerado com sucesso em: {caminho_saida}")

except Exception as e:
    print(f"\n[ERRO]: {e}")