import pandas as pd
import numpy as np
import folium
from folium import DivIcon, Element
import os
import alphashape
from shapely.geometry import Polygon
from pyproj import Geod

# ==============================================================================
# 1. CONFIGURAÇÕES E CAMINHOS DOS ARQUIVOS
# ==============================================================================
pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto\Desenho das zonas'

arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 
arquivo_concorrentes = 'Mapas_Concorrentes.xlsx' 

ESTILO_MAPA = 'CartoDB dark_matter'
TAMANHO_PINO_PM = 50
TAMANHO_PINO_CONC = 40
COR_PIN_NORMAL = "#00D4FF"   
COR_PIN_ALERTA = "#FF0000"   
COR_PIN_ULTRAFARMA = "#F5F114"   

CORES_ZONAS = {
    'Sul': "#FA4B4B", 'Leste': "#640404", 'Norte': "#00C8E2", 
    'Oeste': "#08016B", 'Centro': "#378392"
}

def gerar_marker_customizado(cor, tamanho, tipo="padrao"):
    svg = f"""<svg width="{tamanho}px" height="{tamanho}px" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
    <path d="M12 2C8.13 2 5 5.13 5 9C5 14.25 12 22 12 22C12 22 19 14.25 19 9C19 5.13 15.87 2 12 2Z" fill="{cor}" stroke="white" stroke-width="1.5"/>
    <circle cx="12" cy="9" r="3" fill="white"/></svg>"""
    return DivIcon(icon_size=(tamanho, tamanho), icon_anchor=(tamanho/2, tamanho), html=svg)

def formatar_moeda(valor):
    return f"R$ {valor:,.2f}"

# ==============================================================================
# 2. LENDO E CRUZANDO AS BASES
# ==============================================================================
print(">>> 1. Lendo as 3 bases de dados...")
try:
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_todas_lojas), dtype={'Filial': str})
    df_conc = pd.read_excel(os.path.join(pasta_rede, arquivo_concorrentes), dtype={'Filial': str})
    
    df_oc.columns = df_oc.columns.str.strip().str.lower()
    df_sp.columns = df_sp.columns.str.strip().str.lower()
    df_conc.columns = df_conc.columns.str.strip().str.lower()
except Exception as e:
    print(f"ERRO ao ler os arquivos: {e}")
    exit()

print(">>> Tratando coordenadas com vírgula para ponto...")
for df in [df_oc, df_sp, df_conc]:
    if 'x' in df.columns and 'latitude' in df.columns: df.drop(columns=['x'], inplace=True)
    if 'y' in df.columns and 'longitude' in df.columns: df.drop(columns=['y'], inplace=True)
    
    for col in ['latitude', 'longitude']:
        if col in df.columns and df[col].dtype == object:
            df[col] = df[col].astype(str).str.replace(',', '.').astype(float)

df_oc['valor_perda'] = pd.to_numeric(df_oc.get('valor_perda', 0), errors='coerce').fillna(0)
df_oc['data'] = pd.to_datetime(df_oc.get('data', pd.Timestamp.now()))

df_sp['zona_sp'] = df_sp.get('zona_sp', '').astype(str).str.strip()
df_sp = df_sp[df_sp['zona_sp'].isin(CORES_ZONAS.keys())]

df_oc['filial'] = df_oc['filial'].astype(str)
df_sp['filial'] = df_sp['filial'].astype(str)

colunas_duplicadas = [c for c in ['zona_sp', 'latitude', 'longitude'] if c in df_oc.columns]
df_oc_limpo = df_oc.drop(columns=colunas_duplicadas)

df_master = pd.merge(df_oc_limpo, df_sp, on='filial', how='inner')

mapa_dados = df_master.groupby(['filial', 'zona_sp', 'latitude', 'longitude']).agg({
    'valor_perda': 'sum',
    'data': 'count'
}).reset_index()

lojas_sem_crime = df_sp[~df_sp['filial'].isin(mapa_dados['filial'])].copy()
lojas_sem_crime['valor_perda'] = 0
lojas_sem_crime['data'] = 0

df_mapa_final = pd.concat([mapa_dados, lojas_sem_crime[['filial', 'zona_sp', 'latitude', 'longitude', 'valor_perda', 'data']]])

# ==============================================================================
# 3. FILTRANDO CONCORRENTES (IGNORANDO PAGUE MENOS) E CATEGORIZANDO
# ==============================================================================
def categorizar_rede_conc(row):
    filial = str(row.get('filial', '')).upper().strip()
    if filial.isdigit(): return 'PM_IGNORAR'
    if 'RDSP' in filial: return 'DSP'
    elif 'RD' in filial: return 'RD'
    else: return 'ULTRAFARMA' # Tudo o que sobrou vira Ultrafarma

df_conc['rede_cat'] = df_conc.apply(categorizar_rede_conc, axis=1)
df_conc = df_conc[df_conc['rede_cat'] != 'PM_IGNORAR']

# ==============================================================================
# 4. DESENHANDO O MAPA E AS ZONAS
# ==============================================================================
print(">>> 2. Desenhando Zonas Operacionais e Plotando Pinos...")
m = folium.Map(location=[-23.5505, -46.6333], zoom_start=11, tiles=ESTILO_MAPA)
geod = Geod(ellps="WGS84")
contagem_lojas_pm_legenda = {}

for zona, cor_f in CORES_ZONAS.items():
    subset = df_mapa_final[df_mapa_final['zona_sp'] == zona]
    contagem_lojas_pm_legenda[zona] = int(subset['filial'].nunique())
    
    if len(subset) >= 4:
        pts = subset[['longitude', 'latitude']].values
        try:
            poly = alphashape.alphashape(pts, 0.5)
            if not poly.is_empty:
                geoms = [poly] if isinstance(poly, Polygon) else list(poly.geoms)
                for g in geoms:
                    if hasattr(g, 'exterior'):
                        area_m2, _ = geod.geometry_area_perimeter(g)
                        area_atual_km2 = abs(area_m2) / 1_000_000
                        coords = [(p[1], p[0]) for p in list(g.exterior.coords)]
                        folium.Polygon(
                            locations=coords, color=cor_f, weight=2.5, fill=True,
                            fill_color=cor_f, fill_opacity=0.03, 
                            tooltip=f"Zona {zona} ({area_atual_km2:.1f} km²)"
                        ).add_to(m)
        except: pass

# ==============================================================================
# 5. INSERINDO OS PINOS
# ==============================================================================
for idx, row in df_mapa_final.iterrows():
    cor = COR_PIN_ALERTA if row['data'] > 0 else COR_PIN_NORMAL
    txt = f"<b>Pague Menos - Filial: {row['filial']}</b><br>Zona: {row['zona_sp']}<br>Ocorrências: {int(row['data'])}<br>Perda: {formatar_moeda(row['valor_perda'])}"
    folium.Marker(
        location=[row['latitude'], row['longitude']],
        popup=folium.Popup(txt, max_width=200),
        icon=gerar_marker_customizado(cor, TAMANHO_PINO_PM)
    ).add_to(m)

print(">>> 3. Plotando Concorrência...")
for idx, row in df_conc.iterrows():
    lat_c = row['latitude']
    lon_c = row['longitude']
    filial_c = str(row.get('filial', 'S/N')).upper()
    categoria = row['rede_cat']
    
    if pd.isna(lat_c) or pd.isna(lon_c): continue

    if categoria == 'DSP': cor_pino = 'lightgray'
    elif categoria == 'RD': cor_pino = 'green'
    else: cor_pino = COR_PIN_ULTRAFARMA

    txt_conc = f"<b>Filial: {filial_c}</b>"
    folium.Marker(
        location=[lat_c, lon_c],
        popup=folium.Popup(txt_conc, max_width=200),
        tooltip=f"{filial_c}",
        icon=gerar_marker_customizado(cor_pino, TAMANHO_PINO_CONC, tipo="padrao")
    ).add_to(m)

# ==============================================================================
# 6. GERANDO PAINEL OPERACIONAL EXPANDIDO
# ==============================================================================
print(">>> 4. Gerando Painel Operacional Expandido...")

conc_grouped_rede = df_conc.groupby(['zona_sp', 'rede_cat']).size().unstack(fill_value=0).reset_index()

for cat in ['RD', 'DSP', 'ULTRAFARMA']:
    if cat not in conc_grouped_rede.columns: conc_grouped_rede[cat] = 0

total_pm_geral = df_mapa_final['filial'].nunique()
total_rd_geral = df_conc[df_conc['rede_cat'] == 'RD'].shape[0]
total_dsp_geral = df_conc[df_conc['rede_cat'] == 'DSP'].shape[0]
total_ultrafarma_geral = df_conc[df_conc['rede_cat'] == 'ULTRAFARMA'].shape[0]

linhas_zonas_resumo_html = ""
zonas_operacionais_definidas = set(CORES_ZONAS.keys())

for zona in sorted(zonas_operacionais_definidas):
    cor_perimetro = CORES_ZONAS[zona]
    qtd_pm = contagem_lojas_pm_legenda.get(zona, 0)
    
    conc_data = conc_grouped_rede[conc_grouped_rede['zona_sp'] == zona]
    if not conc_data.empty:
        qtd_rd = conc_data.iloc[0].get('RD', 0)
        qtd_dsp = conc_data.iloc[0].get('DSP', 0)
        qtd_ultrafarma = conc_data.iloc[0].get('ULTRAFARMA', 0)
    else:
        qtd_rd, qtd_dsp, qtd_ultrafarma = 0, 0, 0

    linhas_zonas_resumo_html += f'''
    <div style="margin-bottom: 7px; border-bottom: 1px solid #eee; padding-bottom: 5px;">
        <b style="color:{cor_perimetro}; font-size:14px; font-weight:bold;">Zona {zona}</b><br>
        <div style="display:flex; justify-content:space-between; margin-top:3px; gap: 4px;">
            <div style="text-align:center; background:#f9f9f9; border-radius:3px; padding: 2px 4px; flex: 1;">
                <span style="color:#555; font-size:11px;">PM:</span> <b style="font-size:13px;">{qtd_pm}</b>
            </div>
            <div style="text-align:center; background:#e8f5e9; border-radius:3px; padding: 2px 4px; flex: 1;">
                <span style="color:green; font-size:11px;">RD:</span> <b style="font-size:13px; color:green;">{qtd_rd}</b>
            </div>
            <div style="text-align:center; background:#eee; border-radius:3px; padding: 2px 4px; flex: 1;">
                <span style="color:#666; font-size:11px;">DSP:</span> <b style="font-size:13px; color:#444;">{qtd_dsp}</b>
            </div>
            <div style="text-align:center; background:#fdfde4; border-radius:3px; padding: 2px 4px; flex: 1;">
                <span style="color:#8a8707; font-size:10px;">ULTRAFARMA:</span> <b style="font-size:13px; color:#8a8707;">{qtd_ultrafarma}</b>
            </div>
        </div>
    </div>
    '''

legenda_expandida_html = f'''
 <div style="position: fixed; bottom: 30px; left: 30px; width: 350px; 
 background-color: white; border:1px solid #bbb; z-index:9999; font-size:13px;
 padding: 15px; border-radius: 8px; box-shadow: 2px 2px 10px rgba(0,0,0,0.2); font-family: sans-serif;">
 
 <h3 style="font-size:16px; font-weight:bold; margin-top:0; margin-bottom:10px; border-bottom:2px solid #ddd; padding-bottom:5px; text-align:center;">PAINEL OPERACIONAL RESUMO</h3>

 <b style="font-size:14px; color:#444;">Rede Pague Menos</b> (Total: {total_pm_geral})<br>
 <div style="display:flex; justify-content:space-between; margin-top:5px; margin-bottom:12px;">
    <div style="text-align:center; border:1px solid #eee; padding: 4px; border-radius:4px; width: 48%;">
        <i style="background:{COR_PIN_ALERTA}; width:13px; height:13px; display:inline-block; border-radius:50%; border:1px solid #fff;"></i> Ocorrência<br>
        <b style="color:{COR_PIN_ALERTA}; font-size:18px;">{int(df_mapa_final[df_mapa_final['data'] > 0].shape[0])}</b> lojas
    </div>
    <div style="text-align:center; border:1px solid #eee; padding: 4px; border-radius:4px; width: 48%;">
        <i style="background:{COR_PIN_NORMAL}; width:13px; height:13px; display:inline-block; border-radius:50%; border:1px solid #fff;"></i> Segura<br>
        <b style="color:#009fc0; font-size:18px;">{int(df_mapa_final[df_mapa_final['data'] == 0].shape[0])}</b> lojas
    </div>
 </div>

 <b style="font-size:14px; color:#444;">Concorrência Mapeada</b><br>
 <div style="display:flex; justify-content:space-between; margin-top:5px; margin-bottom:12px; font-size:13px; gap: 5px;">
    <div style="text-align:center; color:green; background:#e8f5e9; padding: 4px; border-radius:4px; flex: 1; font-weight:bold;">
        RD<br><b style="font-size:16px;">{total_rd_geral}</b>
    </div>
    <div style="text-align:center; color:#444; background:#eee; padding: 4px; border-radius:4px; flex: 1; font-weight:bold;">
        DSP<br><b style="font-size:16px;">{total_dsp_geral}</b>
    </div>
    <div style="text-align:center; color:#8a8707; background:#fdfde4; padding: 4px; border-radius:4px; flex: 1; font-weight:bold;">
        Ultrafarma<br><b style="font-size:16px;">{total_ultrafarma_geral}</b>
    </div>
 </div>

 <h4 style="font-size:14px; font-weight:bold; margin-top:10px; margin-bottom:8px; text-decoration: underline;">Resumo por Perímetro Operacional</h4>
 {linhas_zonas_resumo_html}
 </div>
'''
m.get_root().html.add_child(Element(legenda_expandida_html))

caminho_mapa_final = os.path.join(pasta_rede, 'Dashboard_Operacional_Consolidado_PM_e_Concorrencia.html')
m.save(caminho_mapa_final)
print(f"\n>>> SUCESSO ABSOLUTO! O Mapa Master Operacional foi gerado e salvo: {caminho_mapa_final}")