import pandas as pd
import numpy as np
import folium
from folium import Element, FeatureGroup, LayerControl
from scipy.spatial import ConvexHull
from sklearn.cluster import DBSCAN
import matplotlib.pyplot as plt
import seaborn as sns
import io
import base64
import os
import math
import requests

# ==========================================================
# 1. CONFIGURAÇÕES INICIAIS E FUNÇÕES
# ==========================================================
pasta_rede = r'c:/Users/143644/Desktop/Rondas Projeto'
pasta_concorrentes = os.path.join(pasta_rede, r'Desenho das zonas')
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 
arquivo_concorrentes = 'Mapas_Concorrentes.xlsx'

CORES_HOTSPOTS = ['#e74c3c', '#9b59b6', '#e67e22', '#f1c40f', '#e84393', '#00cec9', '#d63031', '#6c5ce7']

def fig_to_base64(fig):
    img = io.BytesIO()
    fig.savefig(img, format='png', bbox_inches='tight')
    img.seek(0)
    return base64.b64encode(img.getvalue()).decode()

def calcular_distancia(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

def obter_rota_osrm(coords_lista):
    coords_str = ";".join([f"{lon},{lat}" for lat, lon in coords_lista])
    url = f"https://router.project-osrm.org/route/v1/driving/{coords_str}?geometries=geojson&overview=full"
    try:
        r = requests.get(url, timeout=10)
        dados = r.json()
        if dados.get('code') == 'Ok':
            rota_ruas_inversa = dados['routes'][0]['geometry']['coordinates']
            rota_ruas = [[lat, lon] for lon, lat in rota_ruas_inversa]
            distancia_real_km = dados['routes'][0]['distance'] / 1000
            duracao_real_min = dados['routes'][0]['duration'] / 60
            return rota_ruas, distancia_real_km, duracao_real_min
        else: return None, 0, 0
    except Exception as e:
        print(f"   [Aviso de Rede] API OSRM bloqueada. Usando Rota Euclidiana.")
        return None, 0, 0

def formatar_moeda(valor):
    return f"R$ {valor:,.2f}"

try:
    print(">>> 1. A Carregar Dados (Pague Menos e Concorrentes)...")
    
    # Leitura Pague Menos
    try:
        df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
        df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))
    except:
        df_oc = pd.read_csv(os.path.join(pasta_rede, 'Base_Ocorrencias_2025_Final.xlsx - Sheet1.csv'))
        df_sp = pd.read_csv(os.path.join(pasta_rede, 'SP_atualizado_com_Zonas.xlsx - Sheet1.csv'))
        
    df_oc.columns = df_oc.columns.str.strip().str.lower()
    df_sp.columns = df_sp.columns.str.strip().str.lower()
    
    df_sp.loc[df_sp['filial'] == 474, 'latitude'] = -23.53955
    df_sp.loc[df_sp['filial'] == 474, 'longitude'] = -46.45515

    df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)
    
    # --- O GRANDE CONSERTO DA DATA ESTÁ AQUI (dayfirst=True) ---
    df_oc['data_hora'] = pd.to_datetime(df_oc['data'], dayfirst=True, errors='coerce')
    df_oc['mes'] = df_oc['data_hora'].dt.month_name(locale='pt_BR.utf8').str.capitalize()
    df_oc['dia_semana'] = df_oc['data_hora'].dt.day_name(locale='pt_BR.utf8').str.capitalize()
    
    cols_drop = ['latitude', 'longitude', 'zona_sp', 'tipo_loja', 'bairro', 'endereco']
    df_oc = df_oc.drop(columns=[c for c in cols_drop if c in df_oc.columns])
    df_sp = df_sp[df_sp['zona_sp'].isin(['Sul', 'Leste', 'Oeste', 'Norte'])] 

    df_master = pd.merge(df_oc, df_sp, on='filial', how='inner')

    # Leitura Concorrentes
    try:
        df_conc = pd.read_excel(os.path.join(pasta_concorrentes, arquivo_concorrentes), dtype={'Filial': str})
        df_conc.columns = df_conc.columns.str.strip().str.lower()
        if 'x' in df_conc.columns: df_conc.drop(columns=['x'], inplace=True)
        if 'y' in df_conc.columns: df_conc.drop(columns=['y'], inplace=True)
        for col in ['latitude', 'longitude']:
            if col in df_conc.columns and df_conc[col].dtype == object:
                df_conc[col] = df_conc[col].astype(str).str.replace(',', '.').astype(float)
    except Exception as e:
        print(f"Não foi possível carregar Concorrentes: {e}")
        df_conc = pd.DataFrame()

    print(">>> 2. A Gerar Gráficos de Sazonalidade (Visão Global 100%)...")
    sns.set_style("whitegrid")
    
    ordem_dias = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']
    
    # Usando o df_master inteiro (sem filtros de rotas) para o gráfico
    df_grafico = df_master.dropna(subset=['dia_semana', 'mes'])
    
    saz_dia = df_grafico['dia_semana'].value_counts().reindex(ordem_dias).fillna(0)
    
    fig, ax = plt.subplots(1, 2, figsize=(16, 5))
    sns.barplot(x=saz_dia.index, y=saz_dia.values, palette='magma', hue=saz_dia.index, legend=False, ax=ax[0])
    ax[0].set_title(f"Dias da Semana Mais Perigosos (Base Global: {int(saz_dia.sum())} Ocorrências)", fontweight='bold', fontsize=14)
    ax[0].set_ylabel("Nº de Assaltos", fontsize=12)
    ax[0].tick_params(axis='x', rotation=45, labelsize=12)
    
    saz_mes = df_grafico['mes'].value_counts()
    sns.barplot(x=saz_mes.index, y=saz_mes.values, palette='Reds_r', hue=saz_mes.index, legend=False, ax=ax[1])
    ax[1].set_title(f"Meses com Mais Ocorrências", fontweight='bold', fontsize=14)
    ax[1].tick_params(axis='x', rotation=45, labelsize=12)
    
    img_sazonalidade = fig_to_base64(fig)
    plt.close()

    print(">>> 3. A Aplicar Filtros Táticos (Top 5, >= 3 Assaltos)...")
    lojas_atacadas = df_master.groupby(['filial', 'latitude', 'longitude', 'zona_sp', 'nome_fantaisa']).agg({
        'valor_perda': 'sum', 'data': 'count'
    }).reset_index()

    lojas_criticas = lojas_atacadas[lojas_atacadas['data'] >= 3].copy()
    lojas_criticas = lojas_criticas.sort_values(by=['zona_sp', 'data', 'valor_perda'], ascending=[True, False, False])
    lojas_top5 = lojas_criticas.groupby('zona_sp').head(5).copy()
    lojas_seguras = df_sp[~df_sp['filial'].isin(lojas_atacadas['filial'])].copy()

    print(">>> 4. A Calcular Rota das Motos (Com OSRM)...")
    
    motos = {
        'MOTO 1 (Sul)': lojas_top5[lojas_top5['zona_sp'] == 'Sul'].copy(),
        'MOTO 2 (Leste)': lojas_top5[lojas_top5['zona_sp'] == 'Leste'].copy(),
        'MOTO 3 (Oeste/Norte)': lojas_top5[lojas_top5['zona_sp'].isin(['Oeste', 'Norte'])].copy()
    }
    
    cores_motos = {'MOTO 1 (Sul)': '#c0392b', 'MOTO 2 (Leste)': '#8e44ad', 'MOTO 3 (Oeste/Norte)': '#e67e22'}
    
    rotas_finais = {}
    html_relatorio_rotas = ""
    
    for nome_moto, df_moto in motos.items():
        if len(df_moto) == 0: continue
            
        df_moto = df_moto.sort_values(by=['data', 'valor_perda'], ascending=[False, False])
        ponto_base = df_moto.iloc[0] 
        outras_lojas = df_moto.iloc[1:].copy()
        
        sequencia_visita = [[ponto_base['latitude'], ponto_base['longitude']]]
        lojas_rota = [f"<b>Filial {ponto_base['filial']}</b> (Abertura/Fechamento) - <b>{ponto_base['data']} Ocorrências</b>"]
        
        if len(outras_lojas) > 0:
            outras_lojas['distancia_base'] = outras_lojas.apply(
                lambda row: calcular_distancia(ponto_base['latitude'], ponto_base['longitude'], row['latitude'], row['longitude']), axis=1)
            outras_lojas = outras_lojas.sort_values('distancia_base')
            
            for _, loja in outras_lojas.iterrows():
                sequencia_visita.append([loja['latitude'], loja['longitude']])
                lojas_rota.append(f"Filial {loja['filial']} (Patrulha)")
                
        sequencia_visita.append([ponto_base['latitude'], ponto_base['longitude']])
        
        print(f"-> A buscar caminhos para {nome_moto} (Base: Lj {ponto_base['filial']})...")
        tracado_ruas, dist_km, duracao_m = obter_rota_osrm(sequencia_visita)
        
        coords_finais = tracado_ruas if tracado_ruas else sequencia_visita
        
        rotas_finais[nome_moto] = {
            'coords': coords_finais, 
            'waypoints': sequencia_visita, 
            'desc': lojas_rota,
            'cor': cores_motos[nome_moto],
            'dist_real': dist_km,
            'tempo_real': duracao_m
        }
        
        txt_km = f"{dist_km:.1f} km" if dist_km > 0 else "N/A"
        txt_min = f"{duracao_m:.0f} min" if duracao_m > 0 else "N/A"

        html_relatorio_rotas += f"""
        <div class="route-box" style="border-left: 5px solid {cores_motos[nome_moto]};">
            <h3 style="margin-top:0; color:#2c3e50;">{nome_moto}</h3>
            <p><b>Base Operacional:</b> Filial {ponto_base['filial']} ({ponto_base['zona_sp']})</p>
            <p><b>Roteiro Diário:</b></p>
            <ol>
                <li>{'</li><li>'.join(lojas_rota)}</li>
            </ol>
            <p style="font-size:12px; color:#7f8c8d;">Tempo de Viagem Limpo: {txt_min} | Trajeto: {txt_km}</p>
        </div>
        """

    print(">>> 5. A Desenhar Mapa Visual...")
    raio_km = 3.0 
    coords = np.radians(lojas_atacadas[['latitude', 'longitude']].values)
    epsilon = raio_km / 6371.0 
    
    db = DBSCAN(eps=epsilon, min_samples=2, algorithm='ball_tree', metric='haversine').fit(coords)
    lojas_atacadas['cluster'] = db.labels_

    m = folium.Map(location=[-23.5505, -46.6333], zoom_start=11, tiles='CartoDB positron')

    legenda_html = """
    <div style="position: fixed; bottom: 30px; left: 30px; z-index:9999; font-size:16px; font-family: sans-serif; background:white; padding:25px; border-radius:12px; border:2px solid #2c3e50; box-shadow: 4px 4px 10px rgba(0,0,0,0.3); min-width: 300px;">
        <h3 style="margin-top:0; border-bottom:1px solid #ddd; padding-bottom:10px;">Legenda Tática de Rotas</h3>
        
        <div style="margin-bottom:12px;">
            <i style="background:dodgerblue; width:18px; height:18px; border-radius:50%; display:inline-block; border: 1px solid #000; vertical-align: middle;"></i> 
            <span style="vertical-align: middle; margin-left:8px;">Loja Segura (Área de Contágio)</span>
        </div>
        <div style="margin-bottom:12px;">
            <i style="background:gray; width:18px; height:18px; border-radius:50%; display:inline-block; border: 1px solid #fff; vertical-align: middle;"></i> 
            <span style="vertical-align: middle; margin-left:8px;">Ataque Fora da Rota (Ignorado)</span>
        </div>
        <div style="margin-bottom:12px;">
            <i style="background:red; width:18px; height:18px; display:inline-block; border: 1px solid #000; vertical-align: middle;"></i> 
            <span style="vertical-align: middle; margin-left:8px;"><b>Loja na Rota (Visita Obrigatória)</b></span>
        </div>
        <div style="margin-bottom:12px;">
            <i style="background:black; width:18px; height:18px; display:inline-block; border: 1px solid #fff; vertical-align: middle;"></i> 
            <span style="vertical-align: middle; margin-left:8px;"><b>Ponto Base (Abertura/Fechamento)</b></span>
        </div>
        <div style="margin-bottom:12px; border-top:1px solid #ddd; padding-top:10px;">
            <i style="background:darkred; width:18px; height:18px; display:inline-block; opacity:0.4; border: 1px solid #000; vertical-align: middle;"></i> 
            <span style="vertical-align: middle; margin-left:8px;">Mancha Criminal Ativa</span>
        </div>
        <div style="margin-bottom:12px;">
            <i style="border: 2px dashed gray; width:18px; height:18px; border-radius:50%; display:inline-block; vertical-align: middle; background: rgba(0,0,0,0.05);"></i> 
            <span style="vertical-align: middle; margin-left:8px;">Raio de Contágio (3km)</span>
        </div>
        <div style="margin-bottom:12px; border-top:1px solid #ddd; padding-top:10px;">
            <b>Concorrência:</b>
            <i style="background:green; width:12px; height:12px; display:inline-block; margin-left:5px;"></i> RD
            <i style="background:darkslategray; width:12px; height:12px; display:inline-block; margin-left:5px;"></i> DSP
            <i style="background:#f1c40f; width:12px; height:12px; display:inline-block; margin-left:5px;"></i> Ultrafarma
        </div>
    </div>
    """
    m.get_root().html.add_child(Element(legenda_html))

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
            lat_c, lon_c = row['latitude'], row['longitude']
            categoria = row['rede_cat']
            if pd.isna(lat_c) or pd.isna(lon_c): continue

            if categoria == 'DSP': cor_pino = 'darkslategray'
            elif categoria == 'RD': cor_pino = 'green'
            else: cor_pino = '#f1c40f'

            folium.RegularPolygonMarker(
                location=[lat_c, lon_c], number_of_sides=4, radius=4, rotation=45,
                color=cor_pino, fill=True, fill_color=cor_pino, fill_opacity=0.8,
                tooltip=f"{categoria}: {str(row.get('filial', 'S/N')).upper()}"
            ).add_to(camada_conc)
        camada_conc.add_to(m)

    for _, row in lojas_seguras.iterrows():
        folium.CircleMarker(location=[row['latitude'], row['longitude']], radius=4, color='darkblue', weight=1, fill=True, fill_color='dodgerblue', fill_opacity=0.6).add_to(m)

    clusters_unicos = lojas_atacadas[lojas_atacadas['cluster'] >= 0]['cluster'].unique()
    for _, row in lojas_atacadas.iterrows():
        folium.Circle(location=[row['latitude'], row['longitude']], radius=3000, color='gray', weight=1, dash_array='5,5', fill=True, fill_opacity=0.05).add_to(m)

    for cluster_id in clusters_unicos:
        subset = lojas_atacadas[lojas_atacadas['cluster'] == cluster_id]
        if len(subset) >= 2:
            pts = subset[['latitude', 'longitude']].values
            try:
                hull = ConvexHull(pts)
                folium.Polygon(locations=pts[hull.vertices].tolist(), color='darkred', weight=2, fill=True, fill_opacity=0.2).add_to(m)
            except: pass

    for _, row in lojas_atacadas.iterrows():
        if row['filial'] not in lojas_top5['filial'].values:
            folium.CircleMarker(location=[row['latitude'], row['longitude']], radius=4, color='white', weight=1, fill=True, fill_color='gray', fill_opacity=0.8, popup=f"Ignorada: Lj {row['filial']}").add_to(m)
        else:
            folium.Marker(
                location=[row['latitude'], row['longitude']],
                icon=folium.Icon(color='red', icon='info-sign'),
                popup=f"<b>Filial {row['filial']} (NA ROTA)</b><br>Zona: {row['zona_sp']}<br>Assaltos: {row['data']}"
            ).add_to(m)

    camada_rotas = FeatureGroup(name="Rotas das 3 Motos", show=True)
    for moto, info in rotas_finais.items():
        folium.PolyLine(locations=info['coords'], color=info['cor'], weight=5, opacity=0.9, tooltip=moto).add_to(camada_rotas)
        folium.Marker(
            location=info['waypoints'][0],
            icon=folium.Icon(color='black', icon='star'),
            popup=f"<b>PONTO BASE</b><br>{moto}"
        ).add_to(camada_rotas)
        
    camada_rotas.add_to(m)
    LayerControl(collapsed=False).add_to(m)

    print(">>> 6. A Exportar Dashboard Gigante...")
    caminho_saida_html = os.path.join(pasta_rede, 'Dashboard_Rotas_Otimizadas_Final.html')
    mapa_path_html = os.path.join(pasta_rede, 'Mapa_Rotas_3Motos_Final.html')
    
    html = f"""
    <!DOCTYPE html>
    <html lang="pt-br">
    <head>
        <meta charset="UTF-8">
        <title>Otimização de Rondas</title>
        <style>
            body {{ font-family: 'Segoe UI', sans-serif; background: #eaeff2; padding: 30px; }}
            .header {{ background: #2c3e50; color: white; padding: 30px; border-radius: 12px; text-align: center; margin-bottom: 30px; }}
            .header h1 {{ font-size: 42px; margin: 0; }}
            .header p {{ font-size: 20px; }}
            .kpi-row {{ display: flex; justify-content: space-between; margin-bottom: 30px; gap: 20px; }}
            .kpi-card {{ background: white; flex: 1; padding: 30px; border-radius: 12px; text-align: center; box-shadow: 0 4px 10px rgba(0,0,0,0.1); border-left: 8px solid #e74c3c; }}
            .kpi-title {{ font-size: 22px; color: #7f8c8d; margin-bottom: 10px; font-weight: bold; }}
            .kpi-val {{ font-size: 48px; font-weight: bold; color: #333; }}
            .kpi-sub {{ font-size: 16px; color: #95a5a6; margin-top: 10px; }}
            .full-card {{ width: 100%; background: white; padding: 25px; border-radius: 12px; margin-bottom: 30px; box-shadow: 0 4px 10px rgba(0,0,0,0.1); box-sizing: border-box; }}
            .routes-container {{ display: flex; justify-content: space-between; gap: 20px; }}
            .route-box {{ flex: 1; background: #f8f9fa; padding: 20px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.05); font-size: 16px; }}
            .route-box ol {{ padding-left: 20px; }}
            .route-box li {{ margin-bottom: 8px; }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>🏍️ ROTEIRIZAÇÃO INTELIGENTE: PONTO-BASE</h1>
            <p>Bases focadas nos polos com mais assaltos + Análise de Concorrência</p>
        </div>

        <div class="kpi-row">
            <div class="kpi-card">
                <div class="kpi-title">Total de Lojas na Rota</div>
                <div class="kpi-val" style="color:#e74c3c;">{len(lojas_top5)} Lojas</div>
                <div class="kpi-sub">Filtro: Top 5 Zonal com >= 3 Assaltos</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Raio de Contágio</div>
                <div class="kpi-val">3 Km</div>
                <div class="kpi-sub">DBSCAN (Mínimo de 2 Lojas)</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Esquadrões Ativos</div>
                <div class="kpi-val">3 Motos</div>
                <div class="kpi-sub">Traçado OSRM (Distância Real)</div>
            </div>
        </div>

        <div class="full-card">
            <h2 style="color:#2c3e50; text-align:center; font-size: 28px; border-bottom: 2px solid #eee; padding-bottom: 10px; margin-bottom: 20px;">Relatório Tático de Patrulha (Trajeto Real)</h2>
            <div class="routes-container">
                {html_relatorio_rotas}
            </div>
        </div>

        <div class="full-card">
            <h2 style="color:#2c3e50; text-align:center; font-size: 28px; border-bottom: 2px solid #eee; padding-bottom: 10px; margin-bottom: 20px;">Panorama Global do Crime (Ocorrências de Toda a Base)</h2>
            <img src="data:image/png;base64,{img_sazonalidade}" width="100%">
        </div>
    </body>
    </html>
    """
    
    m.save(mapa_path_html)
    with open(caminho_saida_html, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"\n[SUCESSO] Relatórios gerados! Gráficos agora mostram a totalidade dos assaltos.")

except Exception as e:
    print(f"\n[ERRO]: {e}")