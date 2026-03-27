import pandas as pd
import numpy as np
import folium
from folium import DivIcon, Element
from scipy.stats import poisson
import io
import base64
import os
import alphashape
from shapely.geometry import Polygon, MultiPolygon
from pyproj import Geod

pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto\Desenho das zonas'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 

ESTILO_MAPA = 'CartoDB voyager' 
TAMANHO_PINO = 30
COR_PIN_NORMAL = "#00D4FF" 
COR_PIN_ALERTA = "#FF0000" 

CORES_ZONAS = {
    'Sul': "#FA4B4B", 'Leste': "#640404", 'Norte': "#00C8E2", 
    'Oeste': "#08016B", 'Centro': "#378392"
}


def gerar_marker_customizado(cor, tamanho):
    """Gera um pino SVG com borda branca para melhor contraste"""
    svg = f"""<svg width="{tamanho}px" height="{tamanho}px" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
    <path d="M12 2C8.13 2 5 5.13 5 9C5 14.25 12 22 12 22C12 22 19 14.25 19 9C19 5.13 15.87 2 12 2Z" fill="{cor}" stroke="white" stroke-width="1.5"/>
    <circle cx="12" cy="9" r="3" fill="white"/></svg>"""
    return DivIcon(icon_size=(tamanho, tamanho), icon_anchor=(tamanho/2, tamanho), html=svg)

def formatar_moeda(valor):
    return f"R$ {valor:,.2f}"


try:
    print(">>> 1. Processando bases de dados...")
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas))

    df_oc.columns = df_oc.columns.str.strip().str.lower()
    df_sp.columns = df_sp.columns.str.strip().str.lower()
    
    df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)
    df_oc['data'] = pd.to_datetime(df_oc['data'])
    
    for col in ['latitude', 'longitude', 'zona_sp', 'bairro', 'endereco']:
        if col in df_oc.columns:
            df_oc = df_oc.drop(columns=[col])

    df_sp['zona_sp'] = df_sp['zona_sp'].astype(str).str.strip()
    df_sp = df_sp[df_sp['zona_sp'].isin(CORES_ZONAS.keys())]

    df_master = pd.merge(df_oc, df_sp, on='filial', how='inner')
    
    mapa_dados = df_master.groupby(['filial', 'zona_sp', 'latitude', 'longitude']).agg({
        'valor_perda': 'sum',
        'data': 'count'
    }).reset_index()

   
    lojas_sem_crime = df_sp[~df_sp['filial'].isin(mapa_dados['filial'])].copy()
    lojas_sem_crime['valor_perda'] = 0
    lojas_sem_crime['data'] = 0
    
    df_mapa_final = pd.concat([mapa_dados, lojas_sem_crime[['filial', 'zona_sp', 'latitude', 'longitude', 'valor_perda', 'data']]])

   
    print(">>> 2. Gerando Mapa e Calculando Áreas de Cobertura...")
    m = folium.Map(location=[-23.5505, -46.6333], zoom_start=11, tiles=ESTILO_MAPA)

    geod = Geod(ellps="WGS84")
    
    
    dados_para_excel = []
    
    contagem_lojas_legenda = {}

    # --- (Alpha Shape e Áreas) ---
    for zona, cor_f in CORES_ZONAS.items():
        subset = df_mapa_final[df_mapa_final['zona_sp'] == zona]
        
        # Variáveis de negócio para esta zona
        lojas_zona = int(subset['filial'].nunique())
        ocorrencias_zona = int(subset['data'].sum())
        perda_zona = float(subset['valor_perda'].sum())
        area_total_km2 = 0.0 
        
        
        contagem_lojas_legenda[zona] = lojas_zona
        
        if len(subset) >= 4:
            pts = subset[['longitude', 'latitude']].values
            try:
                poly = alphashape.alphashape(pts, 0.5)
                
                if not poly.is_empty:
                    if isinstance(poly, Polygon):
                        geoms = [poly]
                    elif isinstance(poly, MultiPolygon):
                        geoms = list(poly.geoms)
                    else:
                        geoms = []

                    for g in geoms:
                        if hasattr(g, 'exterior'):
                            # Cálculo geodésico da área
                            area_m2, _ = geod.geometry_area_perimeter(g)
                            area_atual_km2 = abs(area_m2) / 1_000_000
                            area_total_km2 += area_atual_km2
                            
                            coords = [(p[1], p[0]) for p in list(g.exterior.coords)]
                            
                            info_zona = f"<div style='min-width: 120px; font-family: sans-serif;'>" \
                                        f"<b>Setor {zona}</b><br>" \
                                        f"Área Coberta: <b>{area_atual_km2:.2f} km²</b></div>"
                            
                            folium.Polygon(
                                locations=coords,
                                color=cor_f,
                                weight=2.5,
                                fill=True,
                                fill_color=cor_f,
                                fill_opacity=0.04, 
                                popup=folium.Popup(info_zona, max_width=250),
                                tooltip=f"Zona {zona} ({area_atual_km2:.1f} km²)"
                            ).add_to(m)
            except Exception as e:
                print(f"Aviso ao processar área da Zona {zona}: {e}")
        
        # Adiciona os dados calculados à lista para o Excel
        dados_para_excel.append({
            'Zona Estratégica': zona,
            'Total de Lojas': lojas_zona,
            'Ocorrências (Qtd)': ocorrencias_zona,
            'Perda Financeira (R$)': perda_zona,
            'Área Coberta (km²)': round(area_total_km2, 2)
        })

    # --- (Adição de Pinos) ---
    for idx, row in df_mapa_final.iterrows():
        cor = COR_PIN_ALERTA if row['data'] > 0 else COR_PIN_NORMAL
        
        lat_j = row['latitude'] + np.random.uniform(-0.0003, 0.0003)
        lon_j = row['longitude'] + np.random.uniform(-0.0003, 0.0003)
        
        txt = f"<b>Filial: {row['filial']}</b><br>Zona: {row['zona_sp']}<br>Ocorrências: {int(row['data'])}<br>Perda: {formatar_moeda(row['valor_perda'])}"
        
        folium.Marker(
            location=[lat_j, lon_j],
            popup=folium.Popup(txt, max_width=200),
            icon=gerar_marker_customizado(cor, TAMANHO_PINO)
        ).add_to(m)

    # --- CONSTRUÇÃO DINÂMICA DA LEGENDA HTML ---
    # Gerar a lista de zonas com as cores e o total de lojas
    linhas_zonas_html = ""
    for zona, cor in CORES_ZONAS.items():
        qtd_lojas = contagem_lojas_legenda.get(zona, 0)
        # Opacidade na cor da zona para refletir o facto de ser uma mancha semitransparente no mapa
        linhas_zonas_html += f'<i style="background:{cor}; width:12px; height:12px; display:inline-block; border:1px solid #777; opacity:0.6; margin-top:3px;"></i> Zona {zona}: <b>{qtd_lojas}</b> lojas<br>'

    legenda_html = f'''
     <div style="position: fixed; bottom: 30px; left: 30px; width: 190px; 
     background-color: white; border:1px solid #bbb; z-index:9999; font-size:11px;
     padding: 12px; border-radius: 6px; box-shadow: 2px 2px 8px rgba(0,0,0,0.2); font-family: sans-serif;">
     
     <b style="font-size:12px;">Status das Lojas</b><br>
     <i style="background:{COR_PIN_ALERTA}; width:12px; height:12px; display:inline-block; border-radius:50%; border:1px solid #fff; margin-top:4px;"></i> Com Ocorrência<br>
     <i style="background:{COR_PIN_NORMAL}; width:12px; height:12px; display:inline-block; border-radius:50%; border:1px solid #fff; margin-top:4px;"></i> Sem Ocorrência<br><br>
     
     <b style="font-size:12px;">Distribuição por Zona</b><br>
     {linhas_zonas_html}
     </div>
    '''
    m.get_root().html.add_child(Element(legenda_html))

  
    caminho_mapa = os.path.join(pasta_rede, 'Mapa_Vigilancia_Final.html')
    m.save(caminho_mapa)
    print(f">>> Mapa finalizado com sucesso em: {caminho_mapa}")

    print(">>> 3. Exportando relatório Excel...")
    df_relatorio = pd.DataFrame(dados_para_excel)
    df_relatorio = df_relatorio.sort_values(by='Perda Financeira (R$)', ascending=False)
    
    caminho_excel = os.path.join(pasta_rede, 'Relatorio_Zonas_Calculadas.xlsx')
    df_relatorio.to_excel(caminho_excel, index=False)
    print(f">>> Relatório Excel gerado com sucesso em: {caminho_excel}")

except Exception as e:
    print(f"Erro no processamento: {str(e)}")