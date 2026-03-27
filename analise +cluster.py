import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import io
import base64
import os
from sklearn.cluster import DBSCAN

# ==========================================================
# 1. CONFIGURAÇÕES
# ==========================================================
pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx'

def fig_to_base64(fig):
    img = io.BytesIO()
    fig.savefig(img, format='png', bbox_inches='tight')
    img.seek(0)
    return base64.b64encode(img.getvalue()).decode()

try:
    print(">>> 1. Carregando dados...")
    try:
        df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
        df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))
        pasta_saida = pasta_rede
    except:
        print("Lendo da pasta atual (local)...")
        df_oc = pd.read_csv('Base_Ocorrencias_2025_Final.xlsx - Sheet1.csv')
        df_sp = pd.read_csv('SP_atualizado_com_Zonas.xlsx - Sheet1.csv')
        pasta_saida = '.'

    # --- LIMPEZA BLINDADA ---
    df_oc.columns = df_oc.columns.str.strip().str.lower()
    df_sp.columns = df_sp.columns.str.strip().str.lower()
    
    # Correção Loja 474
    df_sp.loc[df_sp['filial'] == 474, 'latitude'] = -23.53955
    df_sp.loc[df_sp['filial'] == 474, 'longitude'] = -46.45515

    # Converte valores e datas
    df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)
    df_oc['data'] = pd.to_datetime(df_oc['data'])
    df_oc['mes'] = df_oc['data'].dt.strftime('%m-%Y') # Formato Mês-Ano
    
    # Remove colunas duplicadas
    cols_drop = ['latitude', 'longitude', 'zona_sp', 'tipo_loja', 'bairro', 'endereco']
    df_oc = df_oc.drop(columns=[c for c in cols_drop if c in df_oc.columns])

    # Zonas válidas
    zonas_permitidas = ['Sul', 'Leste', 'Norte', 'Oeste', 'Centro']
    df_sp['zona_sp'] = df_sp['zona_sp'].astype(str).str.strip()
    df_sp = df_sp[df_sp['zona_sp'].isin(zonas_permitidas)]

    # Merge Mestre
    df_master = pd.merge(df_oc, df_sp, on='filial', how='inner')

    print(">>> 2. Gerando Análises e Gráficos...")
    sns.set_style("whitegrid")

    # ==========================================================
    # ANÁLISE 1: DIAS DE PAZ (GRÁFICO LIMPO + TABELA HTML)
    # ==========================================================
    df_master = df_master.sort_values(['filial', 'data'])
    df_master['dias_paz'] = df_master.groupby('filial')['data'].diff().dt.days
    
    reincidentes = df_master.dropna(subset=['dias_paz']).copy()
    lojas_paz = reincidentes.groupby(['zona_sp', 'filial'])['dias_paz'].mean().reset_index()
    lojas_paz = lojas_paz.sort_values(['zona_sp', 'dias_paz'], ascending=[True, True])
    
    img_paz_zona = ""
    tabela_paz_html = ""
    media_geral = 0
    
    if len(reincidentes) > 0:
        media_geral = int(reincidentes['dias_paz'].mean())
        paz_por_zona = reincidentes.groupby('zona_sp')['dias_paz'].mean().reset_index().sort_values('dias_paz')
        
        # Gráfico de Barras Limpo
        fig1, ax1 = plt.subplots(figsize=(6, 4))
        sns.barplot(data=paz_por_zona, x='zona_sp', y='dias_paz', palette='Reds_r', ax=ax1)
        ax1.set_title("Média de Dias de Paz por Zona")
        ax1.set_ylabel("Dias (Média)")
        ax1.set_xlabel("Zona")
        
        for p in ax1.patches:
            ax1.annotate(f"{int(p.get_height())} d", (p.get_x() + p.get_width() / 2., p.get_height()), 
                         ha='center', va='bottom', fontsize=10, color='black', xytext=(0, 3), textcoords='offset points')
                         
        img_paz_zona = fig_to_base64(fig1)
        plt.close()

        # Montagem da Tabela HTML Elegante
        tabela_paz_html = """
        <table class="styled-table">
            <thead>
                <tr>
                    <th>Zona</th>
                    <th>Filial (Loja)</th>
                    <th>Dias de Paz</th>
                </tr>
            </thead>
            <tbody>
        """
        for _, row in lojas_paz.iterrows():
            # Destaca em vermelho quem tem menos de 10 dias de paz
            cor_alerta = "color: red; font-weight: bold;" if row['dias_paz'] < 10 else ""
            tabela_paz_html += f"""
                <tr>
                    <td>{row['zona_sp']}</td>
                    <td>Lj {int(row['filial'])}</td>
                    <td style='{cor_alerta}'>{int(row['dias_paz'])} dias</td>
                </tr>
            """
        tabela_paz_html += "</tbody></table>"

    # ==========================================================
    # ANÁLISE 2: ANNOTATED HEATMAP (ZONA vs MÊS)
    # ==========================================================
    # Conta quantas ocorrências por zona e por mês
    heatmap_data = df_master.groupby(['zona_sp', 'mes'])['filial'].count().unstack(fill_value=0)
    
    fig2, ax2 = plt.subplots(figsize=(8, 4))
    # annot=True é o que coloca os números dentro dos quadradinhos
    sns.heatmap(heatmap_data, annot=True, fmt="d", cmap="YlOrRd", linewidths=.5, cbar_kws={'label': 'Qtd de Assaltos'}, ax=ax2)
    ax2.set_title("Mapa de Calor: Concentração de Assaltos (Mês x Zona)", fontsize=12, pad=15)
    ax2.set_ylabel("Zona")
    ax2.set_xlabel("Mês")
    img_heatmap = fig_to_base64(fig2)
    plt.close()

    # ==========================================================
    # ANÁLISE 3: CLUSTERIZAÇÃO ESPACIAL (HOTSPOTS DBSCAN)
    # ==========================================================
    raio_km = 1.0
    coords = np.radians(df_master[['latitude', 'longitude']].values)
    epsilon = raio_km / 6371.0 
    
    db = DBSCAN(eps=epsilon, min_samples=3, algorithm='ball_tree', metric='haversine').fit(coords)
    df_master['cluster_risco'] = db.labels_
    hotspots = df_master[df_master['cluster_risco'] >= 0].copy()
    
    fig3, ax3 = plt.subplots(figsize=(8, 5))
    sns.scatterplot(data=df_sp, x='longitude', y='latitude', color='lightgray', alpha=0.5, label='Lojas Seguras', ax=ax3)
    
    if len(hotspots) > 0:
        sns.scatterplot(data=hotspots, x='longitude', y='latitude', hue='cluster_risco', 
                        palette='tab10', s=100, marker='o', edgecolor='black', ax=ax3)
        ax3.set_title("Hotspots de Crime (Raio de 2km)")
    else:
        ax3.set_title("Nenhum Hotspot Encontrado")
        
    ax3.legend(title="Quadrilhas / Manchas")
    img_hotspot = fig_to_base64(fig3)
    plt.close()

    # ==========================================================
    # 4. DASHBOARD HTML FINAL
    # ==========================================================
    print(">>> 3. Montando Dashboard...")
    
    html = f"""
    <!DOCTYPE html>
    <html lang="pt-br">
    <head>
        <meta charset="UTF-8">
        <title>Inteligência Avançada de Segurança</title>
        <style>
            body {{ font-family: 'Segoe UI', sans-serif; background: #eaeff2; padding: 20px; }}
            .header {{ background: #2c3e50; color: white; padding: 20px; border-radius: 8px; text-align: center; margin-bottom: 20px; }}
            .kpi-row {{ display: flex; justify-content: space-between; margin-bottom: 20px; }}
            .kpi-card {{ background: white; width: 32%; padding: 20px; border-radius: 8px; text-align: center; box-shadow: 0 2px 5px rgba(0,0,0,0.1); border-left: 5px solid #e74c3c; }}
            .kpi-val {{ font-size: 28px; font-weight: bold; color: #333; }}
            .charts-grid {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 20px; margin-bottom: 20px; }}
            .chart-card {{ flex: 1; background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }}
            
            /* Estilo da Tabela */
            .table-container {{ flex: 1; background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); max-height: 400px; overflow-y: auto; }}
            .styled-table {{ width: 100%; border-collapse: collapse; font-size: 14px; text-align: left; }}
            .styled-table thead tr {{ background-color: #2c3e50; color: #ffffff; text-align: left; }}
            .styled-table th, .styled-table td {{ padding: 12px 15px; border-bottom: 1px solid #dddddd; }}
            .styled-table tbody tr:nth-of-type(even) {{ background-color: #f3f3f3; }}
            .styled-table tbody tr:hover {{ background-color: #f1c40f; color: black; }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>🛡️ DASHBOARD DE INTELIGÊNCIA AVANÇADA</h1>
            <p>Hotspots, Mapa de Calor Anotado e Reincidência</p>
        </div>

        <div class="kpi-row">
            <div class="kpi-card">
                <div>Tempo Médio Geral de "Paz"</div>
                <div class="kpi-val" style="color:#e74c3c;">{media_geral} Dias</div>
            </div>
            <div class="kpi-card">
                <div>Total de Lojas Reincidentes</div>
                <div class="kpi-val">{len(lojas_paz)} Lojas</div>
            </div>
            <div class="kpi-card">
                <div>Manchas Criminais (Hotspots)</div>
                <div class="kpi-val">{df_master['cluster_risco'].max() + 1 if df_master['cluster_risco'].max() >= 0 else 0}</div>
            </div>
        </div>

        <h3 style="color:#2c3e50;">Reincidência: Análise de "Dias de Paz"</h3>
        <div class="charts-grid">
            <div class="chart-card">
                <img src="data:image/png;base64,{img_paz_zona}" width="100%">
            </div>
            <div class="table-container">
                <h4 style="margin-top:0; color:#2c3e50; text-align:center;">Detalhamento por Loja</h4>
                {tabela_paz_html}
            </div>
        </div>

        <h3 style="color:#2c3e50;">Espacial e Temporal</h3>
        <div class="charts-grid">
            <div class="chart-card">
                <img src="data:image/png;base64,{img_heatmap}" width="100%">
            </div>
            <div class="chart-card">
                <img src="data:image/png;base64,{img_hotspot}" width="100%">
            </div>
        </div>
        
    </body>
    </html>
    """

    caminho_saida = os.path.join(pasta_saida, 'Dashboard_Inteligencia_Avancada.html')
    with open(caminho_saida, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"\n[SUCESSO] Dashboard com Tabela e Annotated Heatmap salvo em: {caminho_saida}")

except Exception as e:
    print(f"\n[ERRO CRÍTICO]: {e}")



#========================================mapa================================
import pandas as pd
import numpy as np
import folium
from folium import Element
from scipy.spatial import ConvexHull
from sklearn.cluster import DBSCAN
import os


pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 

CORES_HOTSPOTS = ['#e74c3c', '#9b59b6', '#e67e22', '#f1c40f', '#e84393', '#00cec9', '#d63031', '#6c5ce7']

try:
    print(">>> 1. Preparando Dados Espaciais...")
    try:
        df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
        df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))
        caminho_saida = os.path.join(pasta_rede, 'Mapa_Raio_DBSCAN.html')
    except:
        df_oc = pd.read_csv('Base_Ocorrencias_2025_Final.xlsx - Sheet1.csv')
        df_sp = pd.read_csv('SP_atualizado_com_Zonas.xlsx - Sheet1.csv')
        caminho_saida = 'Mapa_Raio_DBSCAN.html'

    df_oc.columns = df_oc.columns.str.strip().str.lower()
    df_sp.columns = df_sp.columns.str.strip().str.lower()
    
    # Correção Loja 474
    df_sp.loc[df_sp['filial'] == 474, 'latitude'] = -23.53955
    df_sp.loc[df_sp['filial'] == 474, 'longitude'] = -46.45515

    df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)
    
    cols_drop = ['latitude', 'longitude', 'zona_sp', 'tipo_loja', 'bairro', 'endereco']
    df_oc = df_oc.drop(columns=[c for c in cols_drop if c in df_oc.columns])
    df_sp = df_sp[df_sp['zona_sp'].isin(['Sul', 'Leste', 'Norte', 'Oeste', 'Centro'])]

    df_master = pd.merge(df_oc, df_sp, on='filial', how='inner')

    # Agrupa lojas atacadas
    lojas_atacadas = df_master.groupby(['filial', 'latitude', 'longitude', 'nome_fantaisa']).agg({
        'valor_perda': 'sum', 'data': 'count'
    }).reset_index()

   
    print(">>> 2. Rodando Inteligência Artificial (DBSCAN)...")
    raio_km = 1.0
    coords = np.radians(lojas_atacadas[['latitude', 'longitude']].values)
    epsilon = raio_km / 6371.0 
    
    db = DBSCAN(eps=epsilon, min_samples=2, algorithm='ball_tree', metric='haversine').fit(coords)
    lojas_atacadas['cluster'] = db.labels_

  
    print(">>> 3. Desenhando o Mapa Visual...")
    m = folium.Map(location=[-23.5505, -46.6333], zoom_start=12, tiles='CartoDB positron')

    # 1. Desenha o Raio de 2km Visível ao redor de TODAS as lojas atacadas
    for _, row in lojas_atacadas.iterrows():
        folium.Circle(
            location=[row['latitude'], row['longitude']],
            radius=1000, # 2000 metros = 2km
            color='gray',
            weight=1,
            dash_array='5, 5', # Linha pontilhada
            fill=True,
            fill_opacity=0.05,
            tooltip=f"Área de busca (1km) da Loja {row['filial']}"
        ).add_to(m)

    # 2. Desenha a "Mancha" (Polígono) se 3 ou mais círculos se tocarem
    clusters_unicos = lojas_atacadas[lojas_atacadas['cluster'] >= 0]['cluster'].unique()
    for cluster_id in clusters_unicos:
        cor_cluster = CORES_HOTSPOTS[cluster_id % len(CORES_HOTSPOTS)]
        subset = lojas_atacadas[lojas_atacadas['cluster'] == cluster_id]
        
        if len(subset) >= 3:
            pts = subset[['latitude', 'longitude']].values
            try:
                hull = ConvexHull(pts)
                folium.Polygon(
                    locations=pts[hull.vertices].tolist(), 
                    color=cor_cluster, weight=3, fill=True, fill_color=cor_cluster, fill_opacity=0.4, 
                    popup=f"<b>HOTSPOT CONFIRMADO</b><br>Mancha Criminal {cluster_id + 1}"
                ).add_to(m)
            except:
                pass

    # 3. Coloca o Ponto Exato da Loja (Bolinha Colorida)
    for _, row in lojas_atacadas.iterrows():
        cid = row['cluster']
        if cid == -1:
            cor_pino = 'vermelho' # Ruído (Isolado)
        else:
            cor_pino = CORES_HOTSPOTS[cid % len(CORES_HOTSPOTS)] # Dentro da mancha
            
        folium.CircleMarker(
            location=[row['latitude'], row['longitude']],
            radius=6, color='white', weight=1, fill=True, fill_color=cor_pino, fill_opacity=1.0,
            popup=f"Filial: {row['filial']}<br>Assaltos: {row['data']}",
        ).add_to(m)

    m.save(caminho_saida)
    print(f"\n[SUCESSO] Mapa explicativo salvo em: {caminho_saida}")

except Exception as e:
    print(f"\n[ERRO]: {e}")    
