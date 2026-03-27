import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import io
import base64
import os

# ==========================================================
# 0. FUNÇÃO PARA FORMATAR NÚMEROS NO PADRÃO BRASILEIRO
# ==========================================================
def formata_br(valor, decimais=0):
    if pd.isna(valor):
        return "0"
    # Formata no padrão americano primeiro
    if decimais > 0:
        s = f"{valor:,.{decimais}f}"
        # Troca vírgula por X, ponto por vírgula, e X por ponto
        return s.replace(',', 'X').replace('.', ',').replace('X', '.')
    else:
        s = f"{valor:,.0f}"
        return s.replace(',', '.')

# ==========================================================
# 1. PARÂMETROS E CARREGAMENTO DA BASE REAL
# ==========================================================
pasta_rede = r'c:/Users/143644/Desktop/Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'

caminho_saida_html = os.path.join(pasta_rede, 'Dashboard_Financeiro_ROI_BaseReal.html')
caminho_excel_financas = os.path.join(pasta_rede, 'Modelagem_Financeira_Rondas_BaseReal.xlsx')

print(">>> 1. Lendo a Base Real de Ocorrências...")
try:
    df_oc = pd.read_excel(os.path.join(pasta_rede, arquivo_ocorrencias))
except:
    df_oc = pd.read_csv(os.path.join(pasta_rede, 'Base_Ocorrencias_2025_Final.xlsx - Sheet1.csv'))

df_oc.columns = df_oc.columns.str.strip().str.lower()
df_oc['valor_perda'] = pd.to_numeric(df_oc['valor_perda'], errors='coerce').fillna(0)

# SOMA O PREJUÍZO EXATO DA SUA PLANILHA
perda_direta_anual = df_oc['valor_perda'].sum()
print(f"   [!] Prejuízo Direto encontrado na base: R$ {formata_br(perda_direta_anual, 2)}")

custo_motos_mensal = 56000.00
custo_motos_anual = custo_motos_mensal * 12

# Multiplicador de Custos Ocultos (Ruptura, Churn, Processos)
multiplicador_oculto = 2.2
perda_real_anual = perda_direta_anual * multiplicador_oculto

# ==========================================================
# 2. MODELAGEM DE CENÁRIOS
# ==========================================================
cenarios = {
    'Cenário Pessimista (Redução 30%)': 0.30,
    'Cenário Realista (Redução 50%)': 0.50,
    'Cenário Otimista (Redução 75%)': 0.75
}

dados_financeiros = []

for nome, tx_reducao in cenarios.items():
    saving_direto = perda_direta_anual * tx_reducao
    
    saving_real = perda_real_anual * tx_reducao
    roi_real = ((saving_real - custo_motos_anual) / custo_motos_anual) * 100
    lucro_operacional = saving_real - custo_motos_anual
    
    dados_financeiros.append({
        'Cenário': nome,
        'Taxa de Eficiência': f"{formata_br(tx_reducao*100)}%",
        'Custo Anual 4 Motos (R$)': custo_motos_anual,
        'Prejuízo Direto Evitado (R$)': saving_direto,
        'Prejuízo Real Evitado (C/ Ocultos) (R$)': saving_real,
        'Lucro/Retorno Gerado (R$)': lucro_operacional,
        'ROI Projetado (%)': roi_real
    })

df_financas = pd.DataFrame(dados_financeiros)
df_financas.to_excel(caminho_excel_financas, index=False)

# ==========================================================
# 3. GERAÇÃO DE GRÁFICOS
# ==========================================================
def fig_to_base64(fig):
    img = io.BytesIO()
    fig.savefig(img, format='png', bbox_inches='tight')
    img.seek(0)
    return base64.b64encode(img.getvalue()).decode()

sns.set_style("whitegrid")

# GRÁFICO 1: Break-even
fig1, ax1 = plt.subplots(figsize=(10, 5))
taxas = np.arange(0, 1.01, 0.05)
custo_linha = np.full(len(taxas), custo_motos_anual)
saving_linha = perda_real_anual * taxas

ax1.plot(taxas * 100, saving_linha, color='#27ae60', linewidth=3, label='Prejuízo Evitado (Saving Real)')
ax1.plot(taxas * 100, custo_linha, color='#c0392b', linewidth=3, linestyle='--', label='Custo Anual (4 Motos)')

break_even_pct = (custo_motos_anual / perda_real_anual) * 100
ax1.axvline(x=break_even_pct, color='gray', linestyle=':', label=f'Break-even ({formata_br(break_even_pct, 1)}%)')
ax1.fill_between(taxas * 100, custo_linha, saving_linha, where=(saving_linha > custo_linha), color='#2ecc71', alpha=0.3, interpolate=True)
ax1.fill_between(taxas * 100, custo_linha, saving_linha, where=(saving_linha <= custo_linha), color='#e74c3c', alpha=0.3, interpolate=True)

ax1.set_title("Ponto de Equilíbrio (Break-Even) da Operação", fontweight='bold', fontsize=14)
ax1.set_xlabel("Eficiência na Redução de Assaltos (%)")
ax1.set_ylabel("Reais (R$)")

# Formatar eixo Y do gráfico 1 para BR
ax1.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, loc: formata_br(x)))

ax1.legend()
img_breakeven = fig_to_base64(fig1)
plt.close()

# GRÁFICO 2: Retorno Financeiro
fig2, ax2 = plt.subplots(figsize=(10, 5))
cores = ['#e74c3c' if v < 0 else '#f39c12' if v < 500000 else '#27ae60' for v in df_financas['Lucro/Retorno Gerado (R$)']]
sns.barplot(x='Cenário', y='Lucro/Retorno Gerado (R$)', data=df_financas, palette=cores, ax=ax2)
ax2.set_title("Lucro Líquido Gerado para a Empresa (Saving - Custos)", fontweight='bold', fontsize=14)
ax2.set_ylabel("Lucro Gerado (R$)")

# Formatar eixo Y do gráfico 2 para BR
ax2.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, loc: formata_br(x)))

for i, v in enumerate(df_financas['Lucro/Retorno Gerado (R$)']):
    ax2.text(i, v + (20000 if v > 0 else -40000), f'R$ {formata_br(v)}', ha='center', fontweight='bold', fontsize=11)

img_cenarios = fig_to_base64(fig2)
plt.close()

# ==========================================================
# 4. EXPORTAÇÃO DO HTML COM NÚMEROS BR
# ==========================================================

# Constrói as linhas da tabela formatadas
linhas_tabela = ""
for d in dados_financeiros:
    linhas_tabela += f"""
    <tr>
        <td><b>{d['Cenário']}</b></td>
        <td>{d['Taxa de Eficiência']}</td>
        <td style='color:#7f8c8d;'>R$ {formata_br(d['Prejuízo Direto Evitado (R$)'])}</td>
        <td style='color:green;'>R$ {formata_br(d['Prejuízo Real Evitado (C/ Ocultos) (R$)'])}</td>
        <td style='color:red;'>R$ {formata_br(d['Custo Anual 4 Motos (R$)'])}</td>
        <td><b>R$ {formata_br(d['Lucro/Retorno Gerado (R$)'])}</b></td>
        <td><b>{formata_br(d['ROI Projetado (%)'], 1)}%</b></td>
    </tr>
    """

html = f"""
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8">
    <title>Business Case - Base Real</title>
    <style>
        body {{ font-family: 'Segoe UI', sans-serif; background: #eaeff2; padding: 20px; }}
        .header {{ background: #1e272e; color: white; padding: 20px; border-radius: 8px; text-align: center; margin-bottom: 20px; }}
        .header h1 {{ margin: 0; font-size: 32px; color: #00cec9; }}
        .kpi-row {{ display: flex; gap: 20px; margin-bottom: 20px; flex-wrap: wrap; }}
        .kpi-card {{ background: white; flex: 1; padding: 20px; border-radius: 8px; text-align: center; border-left: 5px solid #3498db; box-shadow: 0 4px 6px rgba(0,0,0,0.1); min-width: 250px; }}
        .kpi-title {{ font-size: 16px; color: #7f8c8d; font-weight: bold; text-transform: uppercase; margin-bottom: 10px; }}
        .kpi-val {{ font-size: 32px; font-weight: bold; color: #2c3e50; }}
        .kpi-sub {{ font-size: 13px; color: #95a5a6; margin-top: 5px; }}
        .full-card {{ background: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); }}
        .graphs {{ display: flex; gap: 20px; flex-wrap: wrap; }}
        .graph-box {{ flex: 1; min-width: 45%; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 15px; }}
        th, td {{ border: 1px solid #ddd; padding: 12px; text-align: center; }}
        th {{ background-color: #2c3e50; color: white; }}
        tr:nth-child(even) {{ background-color: #f2f2f2; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>📊 MODELAGEM FINANCEIRA (BASE DE OCORRÊNCIAS REAL)</h1>
        <p>Análise de Viabilidade (Saving projetado com as 4 Motos Otimizadas pelo Algoritmo)</p>
    </div>

    <div class="kpi-row">
        <div class="kpi-card" style="border-color: #e74c3c;">
            <div class="kpi-title">Perda Direta (Soma da Planilha)</div>
            <div class="kpi-val" style="color: #e74c3c;">R$ {formata_br(perda_direta_anual)}</div>
            <div class="kpi-sub">Valor cru roubado da loja</div>
        </div>
        <div class="kpi-card" style="border-color: #8e44ad;">
            <div class="kpi-title">Perda Real Projetada</div>
            <div class="kpi-val">R$ {formata_br(perda_real_anual)}</div>
            <div class="kpi-sub">Com Custos Ocultos de Varejo ({formata_br(multiplicador_oculto, 1)}x)</div>
        </div>
        <div class="kpi-card" style="border-color: #f1c40f;">
            <div class="kpi-title">OPEX (Custo Anual Frota)</div>
            <div class="kpi-val">R$ {formata_br(custo_motos_anual)}</div>
            <div class="kpi-sub">4 Motos (R$ 56.000 / mês)</div>
        </div>
        <div class="kpi-card" style="border-color: #2ecc71;">
            <div class="kpi-title">Ponto de Equilíbrio (Break-Even)</div>
            <div class="kpi-val" style="color: #2ecc71;">{formata_br(break_even_pct, 1)}%</div>
            <div class="kpi-sub">Eficiência mínima para lucrar</div>
        </div>
    </div>

    <div class="full-card">
        <h2 style="color: #2c3e50; border-bottom: 2px solid #eee; padding-bottom: 10px;">Projeções Financeiras por Cenário</h2>
        <table>
            <tr>
                <th>Cenário</th>
                <th>Redução Assaltos</th>
                <th>Saving Direto</th>
                <th>Saving Real (+ Ocultos)</th>
                <th>Custo 4 Motos (Ano)</th>
                <th>Lucro Líquido Gerado</th>
                <th>ROI Projetado</th>
            </tr>
            {linhas_tabela}
        </table>
    </div>

    <div class="graphs">
        <div class="full-card graph-box">
            <img src="data:image/png;base64,{img_breakeven}" width="100%">
        </div>
        <div class="full-card graph-box">
            <img src="data:image/png;base64,{img_cenarios}" width="100%">
        </div>
    </div>

</body>
</html>
"""

with open(caminho_saida_html, 'w', encoding='utf-8') as f:
    f.write(html)

print(f"\n[SUCESSO] Dashboard com formatação BR gerado em: {caminho_saida_html}")