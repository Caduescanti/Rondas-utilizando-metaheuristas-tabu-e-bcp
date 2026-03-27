import pandas as pd
import numpy as np
import folium
from folium import Element, FeatureGroup, LayerControl, DivIcon
from scipy.spatial import ConvexHull
from sklearn.cluster import KMeans
import io
import base64
import os
import math
import requests
import copy
import matplotlib.pyplot as plt
import seaborn as sns


pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto' # Deixe o caminho da sua rede aqui

arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_lojas = 'SP_atualizado_com_Zonas.xlsx'
arquivo_sla = 'Planilha_Rotas_BCP_SLA_TrechoATrecho.xlsx'

caminho_master = os.path.join(pasta_rede, 'Dashboard_Master_Diretoria.html')
caminho_mapa_bcp = os.path.join(pasta_rede, 'Mapa_BCP_4Motos_SLA_TrechoATrecho.html')
caminho_tabela_sla = os.path.join(pasta_rede, 'Relatorio_SLA_Tabela.html')
caminho_panorama = os.path.join(pasta_rede, 'Panorama_Perdas_Top5.html')

def fig_to_base64(fig):
    img = io.BytesIO()
    fig.savefig(img, format='png', bbox_inches='tight')
    img.seek(0)
    return base64.b64encode(img.getvalue()).decode()


# 1. GERAR O PANORAMA FINANCEIRO 

print(">>> 1. Gerando Aba do Panorama Financeiro (Design Ultra-Slim)...")
try:
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
    df_sp = pd.read_excel(os.path.join(pasta_rede, arquivo_lojas))
except:
    df_oc = pd.read_csv('Base_Ocorrencias_2025_Final.xlsx - Sheet1.csv')
    df_sp = pd.read_csv('SP_atualizado_com_Zonas.xlsx - Sheet1.csv')

df_oc.columns = df_oc.columns.str.strip().str.lower()
df_sp.columns = df_sp.columns.str.strip().str.lower()

colunas_zona_oc = [c for c in df_oc.columns if 'zona' in c]
if colunas_zona_oc:
    df_oc.rename(columns={colunas_zona_oc[0]: 'zona_sp'}, inplace=True)
    df_analise = df_oc.copy()
else:
    col_zona_sp = [c for c in df_sp.columns if 'zona' in c][0]
    df_sp.rename(columns={col_zona_sp: 'zona_sp'}, inplace=True)
    df_analise = pd.merge(df_oc, df_sp[['filial', 'zona_sp']], on='filial', how='left')

df_analise['valor_perda'] = pd.to_numeric(df_analise['valor_perda'], errors='coerce').fillna(0)
df_analise['data'] = pd.to_datetime(df_analise['data'])
df_analise['mes_ano'] = df_analise['data'].dt.strftime('%m-%Y')
df_analise['periodo'] = df_analise['data'].dt.to_period('M')
df_analise['zona_sp'] = df_analise['zona_sp'].fillna('Não Identificada')

resumo_mes = df_analise.groupby(['periodo', 'mes_ano'])['valor_perda'].sum().reset_index().sort_values('periodo')

plt.figure(figsize=(12, 4.2))
sns.set_style("whitegrid")

ax = sns.barplot(
    data=resumo_mes, 
    x='mes_ano', 
    y='valor_perda', 
    hue='mes_ano', 
    palette='GnBu', 
    legend=False
)

plt.title('Evolução do Prejuízo Financeiro - Ano Base 2025', fontsize=14, fontweight='bold', color='#2c3e50')
plt.xlabel('Mês e Ano', fontsize=10)
plt.ylabel('Prejuízo (R$)', fontsize=10)
plt.xticks(rotation=45)

for p in ax.patches:
    height = p.get_height()
    if height > 0:
        ax.annotate(f"R$ {height/1000:.0f}k", (p.get_x() + p.get_width() / 2., height), ha='center', va='bottom', fontsize=9, fontweight='bold', color='#2c3e50')
        
img_grafico = fig_to_base64(plt.gcf())
plt.close()

top_lojas = df_analise.groupby(['zona_sp', 'filial']).agg({'valor_perda': 'sum', 'data': 'count'}).rename(columns={'data': 'Qtd_Assaltos'}).reset_index()
html_top5 = ""
zonas_validas = top_lojas['zona_sp'].unique()

for zona in sorted(zonas_validas):
    dados_zona = top_lojas[top_lojas['zona_sp'] == zona].sort_values('valor_perda', ascending=False).head(5)
    
    html_top5 += f"""
    <div style="flex: 1; min-width: 200px; background: white; padding: 10px; border-radius: 6px; box-shadow: 0 2px 6px rgba(0,0,0,0.05); border-top: 3px solid #00cec9; margin-bottom: 8px;">
        <h3 style="margin-top:0; margin-bottom:8px; font-size:12px; color:#2c3e50; text-align:center; text-transform:uppercase; letter-spacing:1px;">Zona: {str(zona).upper()}</h3>
        <table style="width: 100%; border-collapse: collapse; font-size: 11px; text-align:center;">
            <tr style="background:#f8f9fa; border-bottom:1px solid #ddd;"><th>Filial</th><th>Assaltos</th><th>Prejuízo (R$)</th></tr>
    """
    for _, row in dados_zona.iterrows():
        html_top5 += f"<tr><td style='padding:4px; border-bottom:1px solid #eee;'><b>{row['filial']}</b></td><td style='padding:4px; border-bottom:1px solid #eee;'>{row['Qtd_Assaltos']}</td><td style='padding:4px; border-bottom:1px solid #eee; color:#00cec9; font-weight:bold;'>R$ {row['valor_perda']:,.2f}</td></tr>"
    html_top5 += "</table></div>"

css_executivo = """
    body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #eaeff2; padding: 10px 15px; margin: 0; }
    .header { background: #2c3e50; color: white; padding: 8px; border-radius: 6px; text-align: center; margin-bottom: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
    .header h1 { margin: 0; font-size: 16px; text-transform: uppercase; letter-spacing: 1px; }
    .header p { margin: 2px 0 0 0; font-size: 11px; color: #bdc3c7; }
    .card { background: white; padding: 10px; border-radius: 6px; box-shadow: 0 2px 6px rgba(0,0,0,0.05); margin-bottom: 10px; text-align: center; }
    .custom-table { width: 100%; border-collapse: collapse; text-align: center; font-size: 12px; }
    .custom-table thead { background-color: #00cec9; color: white; position: sticky; top: 0; z-index: 10; }
    .custom-table th, .custom-table td { padding: 8px; border: 1px solid #ddd; }
    .custom-table tbody tr:nth-of-type(even) { background-color: #f9f9f9; }
    .custom-table tbody tr:hover { background-color: rgba(0, 206, 201, 0.1); }
    .table-container { background: white; padding: 10px; border-radius: 6px; box-shadow: 0 2px 6px rgba(0,0,0,0.05); overflow-x: auto; height: 80vh; overflow-y: auto; }
"""

html_panorama = f"""
<!DOCTYPE html><html lang="pt-br"><head><meta charset="UTF-8">
<meta http-equiv="X-UA-Compatible" content="IE=edge">
<title>Panorama Financeiro</title>
<style>{css_executivo}</style></head><body>
    <div class="header"><h1> PANORAMA DE PERDAS FINANCEIRAS (2025)</h1><p>Curva de Prejuízo Mensal e Lojas Críticas</p></div>
    <div class="card"><img src="data:image/png;base64,{img_grafico}" width="100%" style="max-width: 850px; margin-top:-5px;"></div>
    <h2 style="color:#2c3e50; margin-bottom:10px; font-size: 16px; text-align: center; margin-top:0;"> Top 5 Lojas Críticas por Zona</h2>
    <div style="display: flex; flex-wrap: wrap; gap: 10px; justify-content: space-between;">{html_top5}</div>
</body></html>
"""
with open(caminho_panorama, 'w', encoding='utf-8') as f: f.write(html_panorama)


# 2. GERAR O RELATÓRIO DA PLANILHA SLA EM HTML

print(">>> 2. Gerando Aba da Tabela SLA...")
try:
    df_sla = pd.read_excel(os.path.join(pasta_rede, arquivo_sla))
except:
    df_sla = pd.read_csv('Planilha_Rotas_BCP_SLA_TrechoATrecho.xlsx - Sheet1.csv')

tabela_html = df_sla.to_html(classes='custom-table', index=False, justify='center')

html_sla = f"""
<!DOCTYPE html><html lang="pt-br"><head><meta charset="UTF-8">
<meta http-equiv="X-UA-Compatible" content="IE=edge">
<title>Relatório Operacional SLA</title>
<style>{css_executivo}</style></head><body>
    <div class="header"><h1> DIRETRIZES DE ROTEIRIZAÇÃO (SLA)</h1><p>Sequência Operacional Trecho a Trecho</p></div>
    <div class="table-container">{tabela_html}</div>
</body></html>
"""
with open(caminho_tabela_sla, 'w', encoding='utf-8') as f: f.write(html_sla)


print(">>> 3. Atualizando o Super Dashboard Master (Menu Retrátil)...")
html_master = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8">
    <meta http-equiv="X-UA-Compatible" content="IE=edge">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Executive Dashboard - Rondas Táticas</title>
    <style>
        :root { --primary-color: #2c3e50; --accent-color: #00cec9; --bg-color: #eaeff2; --sidebar-bg: #1e272e; --text-light: #ecf0f1; --hover-color: #34495e; }
        body { margin: 0; padding: 0; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; display: flex; height: 100vh; background-color: var(--bg-color); overflow: hidden; }
        
        /* O "CANO": Menu lateral retrátil */
        .sidebar { 
            width: 60px; 
            background-color: var(--sidebar-bg); 
            color: var(--text-light); 
            display: flex; 
            flex-direction: column; 
            box-shadow: 2px 0 10px rgba(0,0,0,0.3); 
            z-index: 1000; 
            overflow-x: hidden; 
            transition: width 0.3s ease; 
            white-space: nowrap; 
        }
        
        .sidebar:hover { width: 300px; }

        .sidebar-header { padding: 15px 0; display: flex; align-items: center; border-bottom: 1px solid rgba(255,255,255,0.1); min-width: 300px; }
        .sidebar-header .icon-logo { min-width: 60px; text-align: center; font-size: 22px; }
        .sidebar-header .text-logo { opacity: 0; transition: opacity 0.3s; }
        .sidebar:hover .sidebar-header .text-logo { opacity: 1; }
        
        .sidebar-header h2 { margin: 0; font-size: 16px; color: var(--accent-color); letter-spacing: 1px; text-transform: uppercase; }
        .sidebar-header p { margin: 2px 0 0 0; font-size: 10px; color: #bdc3c7; }
        
        .menu { list-style: none; padding: 0; margin: 10px 0; flex-grow: 1; }
        
        .menu-section { padding: 10px 0 5px 20px; font-size: 10px; color: #7f8c8d; text-transform: uppercase; letter-spacing: 1px; font-weight: bold; opacity: 0; transition: opacity 0.3s; }
        .sidebar:hover .menu-section { opacity: 1; }
        
        .menu-item { cursor: pointer; border-left: 3px solid transparent; transition: all 0.2s ease; font-size: 13px; font-weight: 500; display: flex; align-items: center; border-radius: 4px; margin: 5px 5px; height: 40px; min-width: 290px;}
        .menu-item .icon { min-width: 50px; text-align: center; font-size: 16px; }
        
        .menu-item:hover { background-color: var(--hover-color); border-left: 3px solid var(--accent-color); color: white; }
        .menu-item.active { background-color: var(--accent-color); border-left: 3px solid #bdc3c7; color: white; font-weight: bold; box-shadow: 0 2px 4px rgba(0,206,201,0.2); }
        
        .content { flex-grow: 1; display: flex; flex-direction: column; background-color: var(--bg-color); transition: margin-left 0.3s ease; }
        
        .topbar { height: 40px; background-color: white; box-shadow: 0 1px 4px rgba(0,0,0,0.1); display: flex; align-items: center; padding: 0 20px; font-size: 14px; font-weight: bold; color: var(--primary-color); z-index: 900; }
        
        .iframe-container { flex-grow: 1; padding: 10px; overflow: hidden; }
        iframe { width: 100%; height: 100%; border: none; border-radius: 6px; box-shadow: 0 1px 5px rgba(0,0,0,0.05); background-color: white; }
        
        .sidebar-footer { padding: 15px 0; text-align: center; font-size: 10px; color: #7f8c8d; border-top: 1px solid rgba(255,255,255,0.1); min-width: 300px; opacity: 0; transition: opacity 0.3s;}
        .sidebar:hover .sidebar-footer { opacity: 1; }
    </style>
</head>
<body>
    <div class="sidebar">
        <div class="sidebar-header">
            <div class="icon-logo"></div>
            <div class="text-logo">
                <h2>PREVENÇÃO ATIVA</h2>
                <p>Data Science & Otimização</p>
            </div>
        </div>
        
        <ul class="menu">
            <div class="menu-section">Visão de Negócio</div>
            <li class="menu-item active" onclick="loadContent(this, 'Panorama_Perdas_Top5.html', 'Panorama Financeiro: Sangramento de 2025 e Lojas Críticas')">
                <div class="icon"></div> Panorama de Perdas (2025)
            </li>
            <li class="menu-item" onclick="loadContent(this, 'Dashboard_Financeiro_ROI_BaseReal.html', 'Business Case (Análise de ROI e Break-Even)')">
                <div class="icon"></div> Viabilidade Financeira (ROI)
            </li>

            <div class="menu-section">Estratégia Vencedora</div>
            <li class="menu-item" onclick="loadContent(this, 'Dashboard_BCP_4Motos_SLA_TrechoATrecho.html', 'Painel de Roteirização Exata (Branch and Price)')">
                <div class="icon"></div> Otimização BCP (4 Motos)
            </li>
            <li class="menu-item" onclick="loadContent(this, 'Relatorio_SLA_Tabela.html', 'Tabela de SLA de Quilometragem (Trecho a Trecho)')">
                <div class="icon"></div> Relatório Operacional (SLA)
            </li>
            <li class="menu-item" onclick="loadContent(this, 'Mapa_BCP_4Motos_SLA_TrechoATrecho.html', 'Mapa Tático Final (Controle de Camadas e Zonas)')">
                <div class="icon"></div> Mapa Tático (Com Layers)
            </li>

            <div class="menu-section">Estudos & Validações</div>
            <li class="menu-item" onclick="loadContent(this, 'Dashboard_Estatistica_Cenarios.html', 'Auditoria Estatística (Testes de Hipótese e Bayes)')">
                <div class="icon"></div> Validação Estatística
            </li>
            <li class="menu-item" onclick="loadContent(this, 'Mapa_DBSCAN_Global_Contagio.html', 'Estudo Espacial: Manchas de Contágio (DBSCAN)')">
                <div class="icon"></div> Zonas de Contágio (DBSCAN)
            </li>
            <li class="menu-item" onclick="loadContent(this, 'Mapa_ROI_DBSCAN.html', 'Análise de Risco Individual por Loja')">
                <div class="icon"></div> Risco e ROI por Loja
            </li>
            <li class="menu-item" onclick="loadContent(this, 'Mapa_Rotas_3Motos_Final.html', 'Cenário Reprovado: Operação com 3 Motos')">
                <div class="icon"></div> Comparativo: 3 Motos
            </li>
        </ul>

        <div class="sidebar-footer">
            Carlos Eduardo © 2026<br>Todos os Direitos Reservados
        </div>
    </div>

    <div class="content">
        <div class="topbar" id="topbar-title">Panorama Financeiro: Sangramento de 2025 e Lojas Críticas</div>
        <div class="iframe-container">
            <iframe id="main-frame" src="Panorama_Perdas_Top5.html"></iframe>
        </div>
    </div>

    <script>
        function loadContent(element, url, title) {
            let items = document.querySelectorAll('.menu-item');
            items.forEach(item => item.classList.remove('active'));
            element.classList.add('active');
            document.getElementById('topbar-title').innerText = title;
            document.getElementById('main-frame').src = url;
        }
    </script>
</body>
</html>
"""

with open(caminho_master, 'w', encoding='utf-8') as f: f.write(html_master)
print(f"\n[SUCESSO] O Dashboard Master foi atualizado COM A TRAVA DE COMPATIBILIDADE!")