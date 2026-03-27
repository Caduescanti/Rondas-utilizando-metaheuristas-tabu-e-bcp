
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
import copy

# ==========================================================
# 1. CONFIGURAÇÕES INICIAIS (ARQUIVOS NOVOS)
# ==========================================================
pasta_rede = r'c:/Users/143644/Desktop/Rondas Projeto'
pasta_concorrentes = os.path.join(pasta_rede, r'Desenho das zonas')
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 
arquivo_concorrentes = 'Mapas_Concorrentes.xlsx'

# Nomes dos NOVOS arquivos gerados (para não subscrever os antigos)
caminho_saida_html = os.path.join(pasta_rede, 'Dashboard_TABU_68Lojas.html')
mapa_path_html = os.path.join(pasta_rede, 'Mapa_TABU_68Lojas.html')

CORES_HOTSPOTS = ['#e74c3c', '#9b59b6', '#e67e22', '#f1c40f', '#e84393', '#00cec9', '#d63031', '#6c5ce7']

# ==========================================================
# 2. FUNÇÕES MATEMÁTICAS E DE ROTEAMENTO
# ==========================================================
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
    # OSRM limite costuma ser 100 pontos. Dividir em 3 motos (aprox 22 lojas cada) passa tranquilo.
    coords_str = ";".join([f"{lon},{lat}" for lat, lon in coords_lista])
    url = f"https://router.project-osrm.org/route/v1/driving/{coords_str}?geometries=geojson&overview=full"
    try:
        r = requests.get(url, timeout=15)
        dados = r.json()
        if dados.get('code') == 'Ok':
            rota_ruas = [[lat, lon] for lon, lat in dados['routes'][0]['geometry']['coordinates']]
            return rota_ruas, dados['routes'][0]['distance'] / 1000, dados['routes'][0]['duration'] / 60
        else: return None, 0, 0
    except Exception as e:
        print(f"   [Aviso de Rede] API OSRM falhou. Usando Rota Euclidiana.")
        return None, 0, 0

def formatar_moeda(valor):
    return f"R$ {valor:,.2f}"

# --- MOTOR DA BUSCA TABU ---
def calcular_custo_rota(rota, matriz_dist):
    return sum(matriz_dist[rota[i]][rota[i+1]] for i in range(len(rota)-1))

def busca_tabu(pontos, max_iter=100, tamanho_tabu=10):
    """
    pontos: lista de dicionários com 'id', 'lat', 'lon'. O index 0 DEVE ser a base.
    """
    n = len(pontos)
    if n <= 3: # Se tem 3 ou menos lojas, não há o que otimizar (Base -> Loja 1 -> Base)
        return [p['id'] for p in pontos] + [pontos[0]['id']]

    # 1. Matriz de Distâncias
    ids = [p['id'] for p in pontos]
    matriz_dist = {i: {j: calcular_distancia(p1['lat'], p1['lon'], p2['lat'], p2['lon']) for j, p2 in zip(ids, pontos)} for i, p1 in zip(ids, pontos)}

    # 2. Solução Inicial (Vizinho Mais Próximo)
    rota_atual = [ids[0]]
    nao_visitados = ids[1:]
    while nao_visitados:
        ultimo = rota_atual[-1]
        proximo = min(nao_visitados, key=lambda x: matriz_dist[ultimo][x])
        rota_atual.append(proximo)
        nao_visitados.remove(proximo)
    rota_atual.append(ids[0]) # Volta pra base

    melhor_rota = copy.deepcopy(rota_atual)
    melhor_custo = calcular_custo_rota(melhor_rota, matriz_dist)
    custo_atual = melhor_custo
    
    lista_tabu = []

    # 3. Iterações da Busca Tabu (Fazendo Swaps no meio da rota)
    for _ in range(max_iter):
        vizinhos = []
        # Troca as lojas do meio (ignorando o primeiro e o ultimo que são a Base)
        for i in range(1, len(rota_atual) - 2):
            for j in range(i + 1, len(rota_atual) - 1):
                rota_vizinha = copy.deepcopy(rota_atual)
                rota_vizinha[i], rota_vizinha[j] = rota_vizinha[j], rota_vizinha[i]
                custo_vizinho = calcular_custo_rota(rota_vizinha, matriz_dist)
                vizinhos.append({'rota': rota_vizinha, 'custo': custo_vizinho, 'movimento': (rota_atual[i], rota_atual[j])})
        
        # Ordena os vizinhos do melhor (menor custo) para o pior
        vizinhos.sort(key=lambda x: x['custo'])
        
        # Escolhe o melhor vizinho que não é Tabu (ou que quebra a regra por ser o Melhor Global)
        for vizinho in vizinhos:
            mov = vizinho['movimento']
            if mov not in lista_tabu or vizinho['custo'] < melhor_custo:
                rota_atual = vizinho['rota']
                custo_atual = vizinho['custo']
                
                lista_tabu.append(mov)
                if len(lista_tabu) > tamanho_tabu:
                    lista_tabu.pop(0) # Remove o mais antigo
                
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
    
    df_sp.loc[df_sp['filial'] == 474, 'latitude'] = -23.53955
    df_sp.loc[df_sp['filial'] == 474, 'longitude'] = -46.45515

    df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)
    df_oc['data_hora'] = pd.to_datetime(df_oc['data'], dayfirst=True, errors='coerce')
    df_oc['mes'] = df_oc['data_hora'].dt.month_name(locale='pt_BR.utf8').str.capitalize()
    df_oc['dia_semana'] = df_oc['data_hora'].dt.day_name(locale='pt_BR.utf8').str.capitalize()
    
    cols_drop = ['latitude', 'longitude', 'zona_sp', 'tipo_loja', 'bairro', 'endereco']
    df_oc = df_oc.drop(columns=[c for c in cols_drop if c in df_oc.columns])
    df_sp = df_sp[df_sp['zona_sp'].isin(['Sul', 'Leste', 'Oeste', 'Norte', 'Centro'])] 

    df_master = pd.merge(df_oc, df_sp, on='filial', how='inner')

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

    print(">>> 2. A Gerar Estatísticas Globais...")
    sns.set_style("whitegrid")
    ordem_dias = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']
    df_grafico = df_master.dropna(subset=['dia_semana', 'mes'])
    saz_dia = df_grafico['dia_semana'].value_counts().reindex(ordem_dias).fillna(0)
    
    fig, ax = plt.subplots(1, 2, figsize=(16, 5))
    sns.barplot(x=saz_dia.index, y=saz_dia.values, palette='magma', hue=saz_dia.index, legend=False, ax=ax[0])
    ax[0].set_title(f"Dias Mais Perigosos (Global: {int(saz_dia.sum())} Ocorrências)", fontweight='bold', fontsize=14)
    ax[0].set_ylabel("Nº de Assaltos")
    ax[0].tick_params(axis='x', rotation=45)
    
    saz_mes = df_grafico['mes'].value_counts()
    sns.barplot(x=saz_mes.index, y=saz_mes.values, palette='Reds_r', hue=saz_mes.index, legend=False, ax=ax[1])
    ax[1].set_title(f"Meses com Mais Ocorrências", fontweight='bold', fontsize=14)
    ax[1].tick_params(axis='x', rotation=45)
    
    img_sazonalidade = fig_to_base64(fig)
    plt.close()

    print(">>> 3. Preparando DADOS DE OTIMIZAÇÃO GLOBAL (68 Lojas)...")
    # REMOVIDOS OS FILTROS DE TOP 5 e >= 3 ASSALTOS! Agora pega TUDO.
    lojas_atacadas = df_master.groupby(['filial', 'latitude', 'longitude', 'zona_sp']).agg({
        'valor_perda': 'sum', 'data': 'count'
    }).reset_index()

    # O dataframe de roteirização agora são TODAS as lojas atacadas
    lojas_roteirizacao = lojas_atacadas.copy()
    lojas_seguras = df_sp[~df_sp['filial'].isin(lojas_atacadas['filial'])].copy()

    print(f"Total de Lojas na Otimização: {len(lojas_roteirizacao)}")

    print(">>> 4. Otimização BUSCA TABU por Esquadrão...")
    motos = {
        'MOTO 1 (Sul)': lojas_roteirizacao[lojas_roteirizacao['zona_sp'] == 'Sul'].copy(),
        'MOTO 2 (Leste)': lojas_roteirizacao[lojas_roteirizacao['zona_sp'] == 'Leste'].copy(),
        'MOTO 3 (Oeste/Norte/Centro)': lojas_roteirizacao[lojas_roteirizacao['zona_sp'].isin(['Oeste', 'Norte', 'Centro'])].copy()
    }
    
    cores_motos = {'MOTO 1 (Sul)': '#c0392b', 'MOTO 2 (Leste)': '#8e44ad', 'MOTO 3 (Oeste/Norte/Centro)': '#e67e22'}
    
    rotas_finais = {}
    html_relatorio_rotas = ""
    
    for nome_moto, df_moto in motos.items():
        if len(df_moto) == 0: continue
            
        # PONTO BASE: A pior loja do grupo assume a liderança
        df_moto = df_moto.sort_values(by=['data', 'valor_perda'], ascending=[False, False])
        
        # Prepara a lista para a Busca Tabu (Index 0 é a Base Obrigatória)
        pontos_tabu = [{'id': row['filial'], 'lat': row['latitude'], 'lon': row['longitude'], 'assaltos': row['data']} for _, row in df_moto.iterrows()]
        
        # RODA A BUSCA TABU
        print(f"-> A Otimizar {nome_moto} (Base Lj {pontos_tabu[0]['id']}) - Lojas na rota: {len(pontos_tabu)}...")
        sequencia_otima_ids = busca_tabu(pontos_tabu, max_iter=150, tamanho_tabu=15)
        
        # Transforma os IDs de volta em Coordenadas na ordem da rota vencedora
        dic_lojas = {p['id']: p for p in pontos_tabu}
        sequencia_visita = [[dic_lojas[id_loja]['lat'], dic_lojas[id_loja]['lon']] for id_loja in sequencia_otima_ids]
        
        # Cria a descrição para o HTML
        lojas_rota_desc = []
        for i, id_loja in enumerate(sequencia_otima_ids[:-1]):
            if i == 0:
                lojas_rota_desc.append(f"<b>Lj {id_loja}</b> (Abertura) - <b>{dic_lojas[id_loja]['assaltos']} Roubos</b>")
            else:
                lojas_rota_desc.append(f"Lj {id_loja} (Patrulha)")
        lojas_rota_desc.append(f"<b>Lj {sequencia_otima_ids[0]}</b> (Fechamento)")

        # Pede ao OSRM para desenhar a rota vencedora
        tracado_ruas, dist_km, duracao_m = obter_rota_osrm(sequencia_visita)
        coords_finais = tracado_ruas if tracado_ruas else sequencia_visita
        
        rotas_finais[nome_moto] = {
            'coords': coords_finais, 'waypoints': sequencia_visita, 
            'desc': lojas_rota_desc, 'cor': cores_motos[nome_moto],
            'dist_real': dist_km, 'tempo_real': duracao_m
        }
        
        txt_km = f"{dist_km:.1f} km" if dist_km > 0 else "N/A"
        txt_min = f"{duracao_m:.0f} min" if duracao_m > 0 else "N/A"

        # Como a lista de 20+ lojas é enorme, vamos condensar no HTML para não quebrar a tela
        lojas_html = " -> ".join([f"<b>{id_}</b>" for id_ in sequencia_otima_ids])

        html_relatorio_rotas += f"""
        <div class="route-box" style="border-left: 5px solid {cores_motos[nome_moto]};">
            <h3 style="margin-top:0; color:#2c3e50;">{nome_moto}</h3>
            <p><b>Base Operacional:</b> Filial {sequencia_otima_ids[0]}</p>
            <p><b>Sequência Otimizada (TABU):</b><br> <span style="font-size:13px; color:#555;">{lojas_html}</span></p>
            <p style="font-size:12px; color:#7f8c8d; border-top:1px solid #ddd; padding-top:8px;">
            Total Lojas: {len(pontos_tabu)} | Tempo Viagem (S/ Trânsito): {txt_min} | Distância: {txt_km}
            </p>
        </div>
        """

    print(">>> 5. A Desenhar Mapa Visual (Todas as 68 Lojas)...")
    db = DBSCAN(eps=3.0/6371.0, min_samples=2, algorithm='ball_tree', metric='haversine').fit(np.radians(lojas_atacadas[['latitude', 'longitude']].values))
    lojas_atacadas['cluster'] = db.labels_

    m = folium.Map(location=[-23.5505, -46.6333], zoom_start=11, tiles='CartoDB positron')

    # Legenda encurtada do mapa (mantida igual ao projeto)
    m.get_root().html.add_child(Element("""
    <div style="position: fixed; bottom: 30px; left: 30px; z-index:9999; font-size:14px; background:white; padding:15px; border-radius:8px; border:2px solid #2c3e50; box-shadow: 2px 2px 5px rgba(0,0,0,0.3);">
        <b>Mapa Tático (Global)</b><br>
        <i style="background:red; width:12px; height:12px; display:inline-block; border-radius:50%;"></i> Loja na Rota<br>
        <i style="background:black; width:12px; height:12px; display:inline-block;"></i> Ponto Base<br>
        <i style="background:darkred; width:12px; height:12px; display:inline-block; opacity:0.4;"></i> Hotspot
    </div>
    """))

    # Concorrentes
    if not df_conc.empty:
        df_conc['rede_cat'] = df_conc.apply(lambda r: 'DSP' if 'RDSP' in str(r.get('filial')).upper() else ('RD' if 'RD' in str(r.get('filial')).upper() else ('ULTRAFARMA' if not str(r.get('filial')).isdigit() else 'PM_IGNORAR')), axis=1)
        for _, row in df_conc[df_conc['rede_cat'] != 'PM_IGNORAR'].iterrows():
            if not pd.isna(row['latitude']):
                cor_pino = 'darkslategray' if row['rede_cat'] == 'DSP' else ('green' if row['rede_cat'] == 'RD' else '#f1c40f')
                folium.RegularPolygonMarker(location=[row['latitude'], row['longitude']], number_of_sides=4, radius=3, rotation=45, color=cor_pino, fill=True, tooltip=f"{row['rede_cat']}").add_to(m)

    # Lojas Seguras e Raio
    for _, row in lojas_seguras.iterrows():
        folium.CircleMarker(location=[row['latitude'], row['longitude']], radius=3, color='dodgerblue', fill=True).add_to(m)
    for _, row in lojas_atacadas.iterrows():
        folium.Circle(location=[row['latitude'], row['longitude']], radius=3000, color='gray', weight=1, dash_array='5,5', fill_opacity=0.02).add_to(m)

    # Hotspots e Lojas Atacadas
    for cluster_id in lojas_atacadas[lojas_atacadas['cluster'] >= 0]['cluster'].unique():
        pts = lojas_atacadas[lojas_atacadas['cluster'] == cluster_id][['latitude', 'longitude']].values
        try: folium.Polygon(locations=pts[ConvexHull(pts).vertices].tolist(), color='darkred', weight=2, fill=True, fill_opacity=0.2).add_to(m)
        except: pass

    for _, row in lojas_atacadas.iterrows():
        folium.Marker(location=[row['latitude'], row['longitude']], icon=folium.Icon(color='red', icon='info-sign'), popup=f"Lj {row['filial']}").add_to(m)

    # Rotas da Busca Tabu
    for moto, info in rotas_finais.items():
        folium.PolyLine(locations=info['coords'], color=info['cor'], weight=4, opacity=0.9, tooltip=moto).add_to(m)
        folium.Marker(location=info['waypoints'][0], icon=folium.Icon(color='black', icon='star'), popup=f"BASE: {moto}").add_to(m)

    print(">>> 6. A Exportar Dashboard Tabu Global...")
    html = f"""
    <!DOCTYPE html><html lang="pt-br"><head><meta charset="UTF-8"><title>Otimização Busca Tabu</title>
    <style>
        body {{ font-family: 'Segoe UI', sans-serif; background: #eaeff2; padding: 20px; }}
        .header {{ background: #2c3e50; color: white; padding: 20px; border-radius: 8px; text-align: center; margin-bottom: 20px; }}
        .kpi-row {{ display: flex; gap: 20px; margin-bottom: 20px; }}
        .kpi-card {{ background: white; flex: 1; padding: 20px; border-radius: 8px; text-align: center; border-left: 5px solid #e74c3c; }}
        .kpi-val {{ font-size: 36px; font-weight: bold; color: #333; }}
        .full-card {{ background: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
        .route-box {{ background: #f8f9fa; padding: 15px; border-radius: 5px; margin-bottom: 10px; }}
    </style></head><body>
        <div class="header"><h1>⚙️ MOTOR BUSCA TABU: ROTA GLOBAL (68 Lojas)</h1><p>Otimização Matemática de todo o parque atacado</p></div>
        <div class="kpi-row">
            <div class="kpi-card"><div>Total Lojas Otimizadas</div><div class="kpi-val">{len(lojas_roteirizacao)}</div></div>
            <div class="kpi-card"><div>Algoritmo VRP</div><div class="kpi-val" style="font-size:24px; padding-top:10px;">Busca Tabu (150 iter)</div></div>
            <div class="kpi-card"><div>Viaturas</div><div class="kpi-val">3 Motos</div></div>
        </div>
        <div class="full-card"><h2>Sequência Matemática (Mais Rápida Encontrada)</h2>{html_relatorio_rotas}</div>
        <div class="full-card"><h2>Sazonalidade Global</h2><img src="data:image/png;base64,{img_sazonalidade}" width="100%"></div>
    </body></html>
    """
    
    m.save(mapa_path_html)
    with open(caminho_saida_html, 'w', encoding='utf-8') as f: f.write(html)

    print(f"\n[SUCESSO ABSOLUTO] Modelagem VRP com Busca Tabu concluída para as 68 lojas!")

except Exception as e:
    print(f"\n[ERRO]: {e}")