import pandas as pd
import os


pasta_rede = r'\\files\VPFinan\Seguranca\Vigilância Eletrônica\Rondas Projeto'
arquivo_ocorrencias = 'Base_Ocorrencias_2025_Final.xlsx'
arquivo_todas_lojas = 'SP_atualizado_com_Zonas.xlsx' 

# Coordenadas Corretas da Filial 474
LAT_CORRETA = -23.53955
LON_CORRETA = -46.45515
FILIAL_ALVO = 474

def atualizar_gps_planilha(caminho_arquivo, filial, nova_lat, nova_lon):
    try:
        print(f"\n>>> Abrindo: {os.path.basename(caminho_arquivo)}")
        df = pd.read_excel(caminho_arquivo)
        
        # Encontra o nome exato das colunas (lidando com maiúsculas/minúsculas)
        col_filial = [c for c in df.columns if str(c).lower().strip() == 'filial'][0]
        col_lat = [c for c in df.columns if 'lat' in str(c).lower()][0]
        col_lon = [c for c in df.columns if 'lon' in str(c).lower()][0]
        
        # Verifica se a filial existe na planilha
        if filial in df[col_filial].values:
            # Atualiza os valores
            df.loc[df[col_filial] == filial, col_lat] = nova_lat
            df.loc[df[col_filial] == filial, col_lon] = nova_lon
            
            # Salva o arquivo sobrescrevendo o original
            df.to_excel(caminho_arquivo, index=False)
            print(f"[SUCESSO] Loja {filial} atualizada e arquivo salvo permanentemente!")
        else:
            print(f"[AVISO] A loja {filial} não existe neste arquivo.")
            
    except Exception as e:
        print(f"[ERRO] Falha ao processar {os.path.basename(caminho_arquivo)}: {e}")


caminho_oc = os.path.join(pasta_rede, arquivo_ocorrencias)
caminho_sp = os.path.join(pasta_rede, arquivo_todas_lojas)

print("INICIANDO CORREÇÃO PERMANENTE DE COORDENADAS...")

# Atualiza a base de Ocorrências
atualizar_gps_planilha(caminho_oc, FILIAL_ALVO, LAT_CORRETA, LON_CORRETA)

# Atualiza a base de Lojas Mestre
atualizar_gps_planilha(caminho_sp, FILIAL_ALVO, LAT_CORRETA, LON_CORRETA)

print("\n>>> CORREÇÃO CONCLUÍDA! Você já pode rodar o Dashboard Master normalmente.")