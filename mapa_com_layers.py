import pandas as pd
import numpy as np
import folium
from folium import Element, FeatureGroup, LayerControl, DivIcon
from scipy.spatial import ConvexHull
from sklearn.cluster import KMeans
import matplotlib.pyplot as plt
import seaborn as sns
import io
import base64
import os
import math
import requests
import copy

# ==========================================================
# 1. CONFIGURAÇÕES INICIAIS
# ==========================================================
pasta_rede = r'c:/Users/143644/Desktop/Rondas Projeto'
pasta_concorrentes = os.path.join(pasta_rede, r'Desenho das zonas')
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 
arquivo_concorrentes = 'Mapas_Concorrentes.xlsx'

caminho_saida_html = os.path.join(pasta_rede, 'Dashboard_TABU_4Motos_Final_Layers.html')
mapa_path_html = os.path.join(pasta_rede, 'Mapa_TABU_4Motos_Final_Layers.html')
caminho_excel_rotas = os.path.join(pasta_rede, 'Planilha_Rotas_4Motos_Final_Layers.xlsx')

# ==========================================================
# 2. FUNÇÕES MATEMÁTICAS E DE ROTEAMENTO
# ==========================================================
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
        r = requests.get(url, timeout=20)
        dados = r.json()
        if dados.get('code') == 'Ok':
            rota_ruas = [[lat, lon] for lon, lat in dados['routes'][0]['geometry']['coordinates']]
            return rota_ruas, dados['routes'][0]['distance'] / 1000, dados['routes'][0]['duration'] / 60
        else: return None, 0, 0
    except Exception as e:
        print(f"   [Aviso de Rede] API OSRM falhou. Usando Rota Euclidiana.")
        return None, 0, 0

def calcular_custo_rota(rota, matriz_dist):
    return sum(matriz_dist[rota[i]][rota[i+1]] for i in range(len(rota)-1))

def busca_tabu(pontos, max_iter=250, tamanho_tabu=30):
    n = len(pontos)
    if n <= 3: 
        return [p['id'] for p in pontos] + [pontos[0]['id']]

    ids = [p['id'] for p in pontos]
    matriz_dist = {i: {j: calcular_distancia(p1['lat'], p1['lon'], p2['lat'], p2['lon']) for j, p2 in zip(ids, pontos)} for i, p1 in zip(ids, pontos)}

    rota_atual = [ids[0]]
    nao_visitados = ids[1:]
    while nao_visitados:
        ultimo = rota_atual[-1]
        proximo = min(nao_visitados, key=lambda x: matriz_dist[ultimo][x])
        rota_atual.append(proximo)
        nao_visitados.remove(proximo)
    rota_atual.append(ids[0])

    melhor_rota = copy.deepcopy(rota_atual)
    melhor_custo = calcular_custo_rota(melhor_rota, matriz_dist)
    custo_atual = melhor_custo
    lista_tabu = []

    for _ in range(max_iter):
        vizinhos = []
        for i in range(1, len(rota_atual) - 2):
            for j in range(i + 1, len(rota_atual) - 1):
                rota_vizinha = copy.deepcopy(rota_atual)
                rota_vizinha[i], rota_vizinha[j] = rota_vizinha[j], rota_vizinha[i]
                custo_vizinho = calcular_custo_rota(rota_vizinha, matriz_dist)
                vizinhos.append({'rota': rota_vizinha, 'custo': custo_vizinho, 'movimento': (rota_atual[i], rota_atual[j])})
        
        vizinhos.sort(key=lambda x: x['custo'])
        
        for vizinho in vizinhos:
            mov = vizinho['movimento']
            if mov not in lista_tabu or vizinho['custo'] < melhor_custo:
                rota_atual = vizinho['rota']
                custo_atual = vizinho['custo']
                lista_tabu.append(mov)
                if len(lista_tabu) > tamanho_tabu: lista_tabu.pop(0) 
                
                if custo_atual < melhor_custo:
                    melhor_rota = copy.deepcopy(rota_atual)
                    melhor_custo = custo_atual
                break

    return melhor_rota

# ==========================================================
# 3. CARREGAMENTO E TRATAMENTO DE DADOS
# ==========================================================
try:
    print(">>> 1. A Carregar Base Global de Dados...")
    try:
        df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
        df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))
    except:
        df_oc = pd.read_csv(os.path.join(pasta_rede, 'Base_Ocorrencias_2025_Final.xlsx - Sheet1.csv'))
        df_sp = pd.read_csv(os.path.join(pasta_rede, 'SP_atualizado_com_Zonas.xlsx - Sheet1.csv'))
        
    df_oc.columns = df_oc.columns.str.strip().str.lower()
    df_sp.columns = df_sp.columns.str.strip().str.lower()
    df_sp = df_sp.drop_duplicates(subset=['filial'])
    
    df_sp.loc[df_sp['filial'] == 474, 'latitude'] = -23.53955
    df_sp.loc[df_sp['filial'] == 474, 'longitude'] = -46.45515

    df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)
    
    # Cruzamento para manter as 68 lojas na base
    lojas_agrupadas = df_oc.groupby('filial').agg({'valor_perda': 'sum', 'data': 'count'}).reset_index()
    df_master = pd.merge(df_sp, lojas_agrupadas, on='filial', how='left').drop_duplicates(subset=['filial'])
    df_master['valor_perda'] = df_master['valor_perda'].fillna(0)
    df_master['data'] = df_master['data'].fillna(0)

    try:
        df_conc = pd.read_excel(os.path.join(pasta_concorrentes, arquivo_concorrentes), dtype={'Filial': str})
        df_conc.columns = df_conc.columns.str.strip().str.lower()
        if 'x' in df_conc.columns: df_conc.drop(columns=['x'], inplace=True)
        if 'y' in df_conc.columns: df_conc.drop(columns=['y'], inplace=True)
        for col in ['latitude', 'longitude']:
            if col in df_conc.columns and df_conc[col].dtype == object:
                df_conc[col] = df_conc[col].astype(str).str.replace(',', '.').astype(float)
    except:
        df_conc = pd.DataFrame()

    print(f">>> 2. Clusterização K-MEANS ({len(df_master)} Lojas)...")
    coords = df_master[['latitude', 'longitude']].values
    kmeans = KMeans(n_clusters=4, random_state=42, n_init=10).fit(coords)
    df_master['esquadrao'] = [f'Esquadrão {c+1}' for c in kmeans.labels_]

    print(">>> 3. Otimização BUSCA TABU...")
    motos = {
        'MOTO 1': df_master[df_master['esquadrao'] == 'Esquadrão 1'].copy(),
        'MOTO 2': df_master[df_master['esquadrao'] == 'Esquadrão 2'].copy(),
        'MOTO 3': df_master[df_master['esquadrao'] == 'Esquadrão 3'].copy(),
        'MOTO 4': df_master[df_master['esquadrao'] == 'Esquadrão 4'].copy()
    }
    
    cores_motos = {'MOTO 1': '#c0392b', 'MOTO 2': '#8e44ad', 'MOTO 3': '#2980b9', 'MOTO 4': '#27ae60'}
    
    rotas_finais = {}
    html_relatorio_rotas = ""
    dados_excel_rotas = []
    
    for nome_moto, df_moto in motos.items():
        if len(df_moto) == 0: continue
            
        df_moto = df_moto.sort_values(by=['data', 'valor_perda'], ascending=[False, False])
        pontos_tabu = [{'id': row['filial'], 'lat': row['latitude'], 'lon': row['longitude'], 'assaltos': row['data']} for _, row in df_moto.iterrows()]
        
        sequencia_otima_ids = busca_tabu(pontos_tabu, max_iter=250, tamanho_tabu=30)
        
        dic_lojas = {p['id']: p for p in pontos_tabu}
        sequencia_visita = [[dic_lojas[id_loja]['lat'], dic_lojas[id_loja]['lon']] for id_loja in sequencia_otima_ids]
        
        ordem = 1
        for id_loja in sequencia_otima_ids[:-1]:
            tipo = "Base Operacional" if ordem == 1 else "Ponto de Passagem"
            dados_excel_rotas.append({'Viatura': nome_moto, 'Ordem': ordem, 'Filial': id_loja, 'Tipo': tipo})
            ordem += 1
        dados_excel_rotas.append({'Viatura': nome_moto, 'Ordem': ordem, 'Filial': sequencia_otima_ids[-1], 'Tipo': "Retorno"})

        tracado_ruas, dist_km, duracao_m = obter_rota_osrm(sequencia_visita)
        coords_finais = tracado_ruas if tracado_ruas else sequencia_visita
        
        rotas_finais[nome_moto] = {
            'coords': coords_finais, 'waypoints': sequencia_visita, 
            'cor': cores_motos.get(nome_moto, 'black'), 'base': pontos_tabu[0]['id']
        }
        
        txt_km = f"{dist_km:.1f} km" if dist_km > 0 else "N/A"
        lojas_html = " -> ".join([f"<b>{id_}</b>" for id_ in sequencia_otima_ids])

        html_relatorio_rotas += f"""
        <div class="route-box" style="border-left: 5px solid {cores_motos.get(nome_moto, 'black')};">
            <h3 style="margin-top:0; color:#2c3e50;">{nome_moto}</h3>
            <p><b>Sequência:</b><br> <span style="font-size:13px; color:#555;">{lojas_html}</span></p>
        </div>
        """

    pd.DataFrame(dados_excel_rotas).to_excel(caminho_excel_rotas, index=False)

    print(">>> 4. A Desenhar Mapa Visual com Controle de Camadas (Layers)...")
    m = folium.Map(location=[-23.5505, -46.6333], zoom_start=11, tiles='CartoDB positron')

    # LEGENDA FIXA
    m.get_root().html.add_child(Element("""
    <div style="position: fixed; bottom: 30px; left: 30px; z-index:9999; font-size:14px; background:rgba(255, 255, 255, 0.95); padding:15px; border-radius:10px; border:2px solid #2c3e50; box-shadow: 2px 2px 10px rgba(0,0,0,0.3);">
        <h4 style="margin-top:0px; margin-bottom:10px; text-align:center;">Legenda</h4>
        <div style="margin-bottom:8px;"><i style="background:darkgreen; width:16px; height:16px; display:inline-block; border-radius:50%; border: 2px solid white; vertical-align: middle;"></i> Ponto Base</div>
        <div style="margin-bottom:8px;"><i style="background:darkred; width:16px; height:16px; display:inline-block; border-radius:50%; border: 2px solid white; vertical-align: middle;"></i> Com Ocorrências</div>
        <div style="margin-bottom:8px;"><i style="background:dodgerblue; width:16px; height:16px; display:inline-block; border-radius:50%; border: 2px solid white; vertical-align: middle;"></i> Segura</div>
    </div>
    """))

    # ==========================================
    # --- A MÁGICA DAS CAMADAS (LAYERS) COMEÇA AQUI ---
    # ==========================================
    
    # Criamos um "FeatureGroup" (um grupo ligável/desligável) para as Lojas e Concorrentes
    grupo_lojas = FeatureGroup(name='🏪 Todas as Lojas Pague Menos')
    grupo_concorrentes = FeatureGroup(name='💊 Concorrentes (RD/DSP/Ultra)')

    if not df_conc.empty:
        df_conc['rede_cat'] = df_conc.apply(lambda r: 'DSP' if 'RDSP' in str(r.get('filial')).upper() else ('RD' if 'RD' in str(r.get('filial')).upper() else ('ULTRAFARMA' if not str(r.get('filial')).isdigit() else 'PM_IGNORAR')), axis=1)
        for _, row in df_conc[df_conc['rede_cat'] != 'PM_IGNORAR'].iterrows():
            if not pd.isna(row['latitude']):
                cor_pino = 'darkslategray' if row['rede_cat'] == 'DSP' else ('green' if row['rede_cat'] == 'RD' else '#f1c40f')
                # Adiciona ao grupo de concorrentes em vez de ir direto pro mapa
                folium.RegularPolygonMarker(location=[row['latitude'], row['longitude']], number_of_sides=4, radius=3, rotation=45, color=cor_pino, fill=True, tooltip=f"{row['rede_cat']}").add_to(grupo_concorrentes)

    for _, row in df_master.iterrows():
        is_base = any(row['filial'] == info['base'] for moto, info in rotas_finais.items())
        is_atacada = row['data'] > 0
        cor_loja = 'darkred' if is_atacada else 'dodgerblue'
        if is_base: cor_loja = 'darkgreen'
        tamanho = 32 if is_base else 24
        fonte = 10 if is_base else 8
        html_icone = f"""<div style="font-size: {fonte}pt; font-weight: bold; color: white; background: {cor_loja}; width: {tamanho}px; height: {tamanho}px; border-radius: 50%; text-align: center; line-height: {tamanho}px; border: 2px solid white; box-shadow: 2px 2px 4px rgba(0,0,0,0.5); margin-left: -{tamanho//2}px; margin-top: -{tamanho//2}px;">{row['filial']}</div>"""
        
        # Adiciona ao grupo de lojas
        folium.map.Marker([row['latitude'], row['longitude']], icon=DivIcon(html=html_icone), popup=f"Lj {row['filial']} - Assaltos: {row['data']}").add_to(grupo_lojas)

    # Adicionamos os grupos ao mapa principal
    grupo_lojas.add_to(m)
    grupo_concorrentes.add_to(m)

    # Agora criamos um "FeatureGroup" para CADA ROTA DE MOTO separadamente
    for moto, info in rotas_finais.items():
        grupo_rota = FeatureGroup(name=f'🏍️ Rota: {moto}')
        # Adiciona a linha da rota dentro do grupo da moto
        folium.PolyLine(locations=info['coords'], color=info['cor'], weight=3, opacity=0.7, tooltip=moto).add_to(grupo_rota)
        # Adiciona o grupo da moto ao mapa
        grupo_rota.add_to(m)

    # O grande final: Adicionar o Controlador de Camadas ao mapa!
    LayerControl(collapsed=False).add_to(m)

    print(">>> 5. A Exportar Dashboard Tabu Global...")
    html = f"""
    <!DOCTYPE html><html lang="pt-br"><head><meta charset="UTF-8"><title>Otimização Busca Tabu (4 Motos)</title>
    <style>
        body {{ font-family: 'Segoe UI', sans-serif; background: #eaeff2; padding: 20px; }}
        .header {{ background: #2c3e50; color: white; padding: 20px; border-radius: 8px; text-align: center; margin-bottom: 20px; }}
        .full-card {{ background: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
        .routes-container {{ display: flex; flex-wrap: wrap; gap: 20px; }}
        .route-box {{ background: #f8f9fa; padding: 15px; border-radius: 5px; margin-bottom: 10px; flex: 1; min-width: 45%; }}
    </style></head><body>
        <div class="header"><h1>⚙️ ROTEIRIZAÇÃO PREVENTIVA GLOBAL</h1></div>
        <div class="full-card"><h2>Sequência Matemática</h2><div class="routes-container">{html_relatorio_rotas}</div></div>
    </body></html>
    """
    
    m.save(mapa_path_html)
    with open(caminho_saida_html, 'w', encoding='utf-8') as f: f.write(html)

    print(f"\n[SUCESSO] Controle de Camadas (Layers) ativado! Você pode ligar e desligar rotas e concorrentes no mapa.")

except Exception as e:
    print(f"\n[ERRO]: {e}")