import pandas as pd
import folium
import os
from folium.features import DivIcon
from scipy.spatial import ConvexHull
import numpy as np

# --- 1. Configurações ---
pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_entrada = 'SP_Classificado_Com_Zonas.xlsx'
arquivo_saida = 'Mapa_Zonas_Planos.html'

TAMANHO_PINO = '18pt' # Ajuste o tamanho 

caminho_entrada = os.path.join(pasta_rede, arquivo_entrada)
caminho_saida = os.path.join(pasta_rede, arquivo_saida)

# Cores das ZONAS (Para as manchas de fundo)
cores_zona = {
    'ZONA NORTE': "#0DD1B7",       # Azul
    'ZONA SUL': "#72D615",         # Vermelho
    'ZONA LESTE': '#008000',       # Verde
    'ZONA OESTE': "#9BC504",       # Laranja
    'CENTRO': "#5950D4",           # Preto
    'CENTRO/EXPANDIDO': '#696969', 
    'OUTROS': '#D3D3D3'
}

try:
    print("Lendo arquivo...")
    df = pd.read_excel(caminho_entrada)
    df = df.dropna(subset=['latitude', 'longitude'])

    print("Gerando mapa...")
    mapa = folium.Map(location=[-23.5505, -46.6333], zoom_start=11)

    # --- 1. DESENHAR AS ÁREAS COLORIDAS (Fundo) ---
    for zona, dados_zona in df.groupby('Zona_SP'):
        zona = str(zona).upper()
        pontos = dados_zona[['latitude', 'longitude']].values
        
        if len(pontos) >= 3:
            try:
                hull = ConvexHull(pontos)
                pontos_borda = pontos[hull.vertices]
                cor = cores_zona.get(zona, '#333333')
                
                folium.Polygon(
                    locations=pontos_borda,
                    color=cor,
                    weight=1,
                    fill=True,
                    fill_color=cor,
                    fill_opacity=0.30,
                    popup=f"Zona: {zona}"
                ).add_to(mapa)
            except:
                pass

    # - PINOS 
    for _, row in df.iterrows():
        zona = str(row.get('Zona_SP', 'OUTROS')).upper()
        
        popup_info = f"<b>{row['Filial']}</b><br>{row['Bairro']}<br>Zona: {zona}"

        folium.Marker(
            location=[row['latitude'], row['longitude']],
            popup=folium.Popup(popup_info, max_width=200),
            tooltip=f"{row['Filial']}",
            icon=DivIcon(
                icon_size=(20, 20),
                icon_anchor=(7, 20),
                html=f'''
                    <div style="font-size: {TAMANHO_PINO}; color: #0000FF; text-shadow: 1px 1px 2px white;">
                        <i class="fa fa-map-marker"></i>
                    </div>
                '''
            )
        ).add_to(mapa)

    mapa.save(caminho_saida)
    print(f"Sucesso! Mapa salvo em: {caminho_saida}")

except Exception as e:
    print(f"Erro: {e}")