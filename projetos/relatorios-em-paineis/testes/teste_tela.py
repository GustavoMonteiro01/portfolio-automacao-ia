"""Abre o painel no navegador e confere o que a tela promete."""

from pathlib import Path

from playwright.sync_api import sync_playwright

PAGINA = Path(__file__).resolve().parent.parent.joinpath("painel-pedidos.html").as_uri()


def main():
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        tela = navegador.new_page(viewport={"width": 1240, "height": 900})
        erros = []
        tela.on("pageerror", lambda e: erros.append(str(e)))
        tela.goto(PAGINA)

        total = tela.evaluate("filtrar().length")
        # os dois períodos têm a mesma duração e não se sobrepõem
        assert tela.evaluate("filtrar(1).length + filtrar().length === PEDIDOS.length")
        # a soma das situações fecha com o total
        partes = tela.evaluate("SITUACOES.map(s => filtrar().filter(p => p.status === s).length)")
        assert sum(partes) == total

        # clicar no indicador filtra a lista, e os números batem
        tela.click('[data-status="Cancelado"]')
        no_card = tela.inner_text('[data-status="Cancelado"] strong')
        assert tela.inner_text("#titulo-lista").startswith(f"{no_card} pedidos")
        assert set(tela.locator("#linhas .st").all_inner_texts()) == {"Cancelado"}

        # o endereço leva os filtros para outra aba
        outra = navegador.new_page()
        outra.goto(tela.url)
        assert outra.input_value("#status") == "Cancelado"
        assert outra.inner_text("#titulo-lista") == tela.inner_text("#titulo-lista")

        # a exportação traz só o que está filtrado
        with tela.expect_download() as baixado:
            tela.click("#exportar")
        linhas = Path(baixado.value.path()).read_text(encoding="utf-8-sig").splitlines()
        assert len(linhas) == int(no_card) + 1
        assert all(";Cancelado;" in linha for linha in linhas[1:])

        # paginação: a última página mostra o último pedido
        tela.click("#limpar")
        while tela.is_enabled("#prox"):
            tela.click("#prox")
        assert tela.inner_text("#faixa").endswith(f"a {total} de {total}")

        # busca sem acento, busca sem resultado e texto malicioso
        tela.fill("#busca", "farmacia")
        assert set(tela.locator("#linhas td:nth-child(3)").all_inner_texts()) == {"Farmácia Foz"}
        tela.fill("#busca", "<img src=x onerror=alert(1)>")
        assert tela.inner_text("#titulo-lista").startswith("0 pedidos")
        assert tela.is_disabled("#exportar")

        # endereço inválido volta ao padrão
        outra.goto(PAGINA + "#dias=999&status=xyz&pagina=-3&ordem=__proto__")
        outra.reload()
        assert outra.input_value("#dias") == "30"
        assert outra.input_value("#status") == ""

        # no celular, a página não rola para o lado
        outra.set_viewport_size({"width": 390, "height": 800})
        assert outra.evaluate("document.documentElement.scrollWidth <= innerWidth")

        assert not erros, erros
        navegador.close()
    print("Tela: todas as verificações passaram")


if __name__ == "__main__":
    main()
