#!/usr/bin/env python3
"""
Gera dados/exemplo/*.csv: histórico FICTÍCIO no mesmo formato da planilha semanal.

Nenhum nome, URL ou saldo vem de cliente real. A semente é fixa, então o
resultado é sempre o mesmo.

Uso: python3 scripts/gerar_dados_exemplo.py
"""
import csv, datetime as dt, os, random

DESTINO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dados", "exemplo")
INICIO, FIM = dt.date(2024, 9, 2), dt.date(2026, 11, 23)     # segundas-feiras
VERTICAIS = ["Segmento A", "Segmento B", "Segmento C"]
TOTAL, PARADOS = 60, 15


def main():
    rnd = random.Random(20261123)
    semanas = [INICIO + dt.timedelta(days=7 * i) for i in range((FIM - INICIO).days // 7 + 1)]
    catalogo, historico = [], []
    for i in range(1, TOTAL + 1):
        nome, url = f"Programa Exemplo {i:02d}", f"exemplo{i:02d}.example.com"
        catalogo.append((nome, VERTICAIS[0 if i % 3 else 1 + i % 2], url))
        porte = rnd.choice([2000, 8000, 25000, 90000])
        usa_areas = rnd.random() < 0.4
        # programa parado: deixa de movimentar entre a semana 20 e a 85 (mais de 180 dias antes do fim)
        ultima = rnd.randint(20, 85) if i > TOTAL - PARADOS else len(semanas)
        principal, areas = rnd.randint(porte // 2, porte * 2), 0
        for s, data in enumerate(semanas):
            if 0 < s < ultima:
                sorteio = rnd.random()
                if sorteio < 0.07:
                    principal += rnd.randint(porte // 4, porte)                     # recarga
                elif sorteio < 0.13 and usa_areas and principal > 100:
                    v = rnd.randint(1, principal // 2); principal -= v; areas += v  # distribuição para área
                elif sorteio < 0.60:
                    principal -= min(principal, rnd.randint(1, max(2, porte // 25)))
                    areas -= min(areas, rnd.randint(0, max(1, porte // 40)))
            historico.append((data.isoformat(), nome, url, principal, areas))
    os.makedirs(DESTINO, exist_ok=True)
    for arquivo, cabecalho, linhas in (
        ("catalogo_programas.csv", ("Catálogo", "Vertical", "URL"), catalogo),
        ("historico_planilha.csv", ("data_ref", "nome", "url", "saldo_principal", "saldo_areas"), historico),
    ):
        with open(os.path.join(DESTINO, arquivo), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter=";", lineterminator="\n"); w.writerow(cabecalho); w.writerows(linhas)
    print(f"{TOTAL} programas fictícios, {len(semanas)} leituras, em {DESTINO}")


if __name__ == "__main__":
    main()
