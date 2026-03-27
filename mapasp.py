import pandas as pd
import numpy as np
import folium
from folium import DivIcon
from scipy.spatial import ConvexHull
import os


ESTILO_MAPA = 'CartoDB voyager' 
COR_PIN_NORMAL = "#80F0F8"   # Azul Pague Menos
COR_PIN_ALERTA = '#e30613'   # Vermelho Alerta

TAMANHO_PINO_NORMAL = 55
TAMANHO_PINO_ALERTA = 55   
LARGURA_POPUP = 200       

CORES_ZONAS = {
    'Sul': "#FA4B4B",      
    'Leste': "#640404",    
    'Norte': "#00C8E2",    
    'Oeste': "#08016B",    
    'Centro': "#378392"
}

COR_LINHA_ZONA = "#160A0A"
OPACIDADE_FUNDO = 0.1


def gerar_marker_customizado(cor, tamanho):
    svg_html = f"""
    <svg width="{tamanho}px" height="{tamanho}px" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M12 2C8.13 2 5 5.13 5 9C5 14.25 12 22 12 22C12 22 19 14.25 19 9C19 5.13 15.87 2 12 2Z" fill="{cor}" stroke="white" stroke-width="1"/>
        <circle cx="12" cy="9" r="3" fill="white"/>
    </svg>
    """
    return DivIcon(
        icon_size=(tamanho, tamanho),
        icon_anchor=(tamanho/2, tamanho),
        html=svg_html
    )


pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 
try:
    print("Lendo bases de dados...")
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))

    df_oc['Valor_Perda'] = pd.to_numeric(df_oc['Valor_Perda'], errors='coerce').fillna(0)
    df_oc['Data'] = pd.to_datetime(df_oc['Data'])
    
   
    resumo_crimes = df_oc.groupby('Filial').agg({
        'Valor_Perda': 'sum',
        'Data': ['count', lambda x: ' | '.join(x.sort_values().dt.strftime('%d/%m'))]
    }).reset_index()
    resumo_crimes.columns = ['Filial', 'Perda_Total', 'Qtd_Assaltos', 'Datas']

    # MERGE: 
    df_mapa = pd.merge(df_sp, resumo_crimes, on='Filial', how='left')
    df_mapa['Perda_Total'] = df_mapa['Perda_Total'].fillna(0)
    df_mapa['Qtd_Assaltos'] = df_mapa['Qtd_Assaltos'].fillna(0)

    
    df_mapa['Zona_Final'] = df_mapa['Zona_SP'].fillna('Outros')

    #  CRIAÇÃO DO MAPA 
    print("Gerando mapa...")
    m = folium.Map(location=[-23.5505, -46.6333], zoom_start=11, tiles=ESTILO_MAPA)

    # DESENHAR ZONAS
    for zona, cor_f in CORES_ZONAS.items():
        subset = df_mapa[df_mapa['Zona_Final'] == zona]
        if len(subset) >= 6:
            pts = subset[['latitude', 'longitude']].values
            try:
                hull = ConvexHull(pts)
                folium.Polygon(
                    locations=pts[hull.vertices].tolist(),
                    color=COR_LINHA_ZONA,
                    weight=1,
                    fill=True,
                    fill_color=cor_f,
                    fill_opacity=OPACIDADE_FUNDO,
                    popup=folium.Popup(f"<b>REGIÃO: {zona.upper()}</b>", max_width=500)
                ).add_to(m)
            except: pass

    # 5. ADICIONAR MARCADORES
    for idx, row in df_mapa.iterrows():
        cor_atual = COR_PIN_ALERTA if row['Qtd_Assaltos'] > 0 else COR_PIN_NORMAL
        tamanho_atual = TAMANHO_PINO_ALERTA if row['Qtd_Assaltos'] > 0 else TAMANHO_PINO_NORMAL
        
        if row['Qtd_Assaltos'] == 0:
            texto_pop = f"Filial: {row['Filial']} - Operação Normal"
        else:
            texto_pop = (f"<b>FILIAL AFETADA: {row['Filial']}</b><br>"
                         f"Prejuízo Total: R$ {row['Perda_Total']:,.2f}<br>"
                         f"Ocorrências: {int(row['Qtd_Assaltos'])}<br>"
                         f"Datas: {row['Datas']}")

        folium.Marker(
            location=[row['latitude'], row['longitude']],
            popup=folium.Popup(texto_pop, max_width=LARGURA_POPUP),
            icon=gerar_marker_customizado(cor_atual, tamanho_atual)
        ).add_to(m)

    caminho_mapa = os.path.join(pasta_rede, 'Mapa_Final_Zonas_Fixo.html')
    m.save(caminho_mapa)
    print(f"\n[SUCESSO] Mapa gerado: {caminho_mapa}")

except Exception as e:
    print(f"\n[ERRO]: {e}")