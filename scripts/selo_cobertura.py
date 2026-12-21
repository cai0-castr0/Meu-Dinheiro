"""Gera o selo (SVG) de cobertura dos testes a partir do coverage.xml do pytest-cov.

Uso:  python scripts/selo_cobertura.py coverage.xml selo.svg
O CI publica o selo no branch `selos`, e o README aponta para ele.
"""

import sys
import xml.etree.ElementTree as ET


def cor(pct: float) -> str:
    if pct >= 90:
        return "#2ea44f"
    if pct >= 75:
        return "#97ca00"
    if pct >= 60:
        return "#dfb317"
    return "#e05d44"


def selo(rotulo: str, valor: str, fundo: str) -> str:
    # largura aproximada (Verdana 11px ~ 6,5px por caractere), como os selos do shields.io
    l1, l2 = 10 + int(len(rotulo) * 6.5), 10 + int(len(valor) * 6.5)
    total = l1 + l2
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="20" role="img" aria-label="{rotulo}: {valor}">
<title>{rotulo}: {valor}</title>
<linearGradient id="s" x2="0" y2="100%"><stop offset="0" stop-color="#bbb" stop-opacity=".1"/>
<stop offset="1" stop-opacity=".1"/></linearGradient>
<clipPath id="r"><rect width="{total}" height="20" rx="3" fill="#fff"/></clipPath>
<g clip-path="url(#r)"><rect width="{l1}" height="20" fill="#555"/><rect x="{l1}" width="{l2}" height="20" fill="{fundo}"/>
<rect width="{total}" height="20" fill="url(#s)"/></g>
<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">
<text x="{l1 / 2}" y="15" fill="#010101" fill-opacity=".3">{rotulo}</text><text x="{l1 / 2}" y="14">{rotulo}</text>
<text x="{l1 + l2 / 2}" y="15" fill="#010101" fill-opacity=".3">{valor}</text><text x="{l1 + l2 / 2}" y="14">{valor}</text></g>
</svg>
"""


def main(origem: str, destino: str) -> float:
    pct = float(ET.parse(origem).getroot().get("line-rate")) * 100
    with open(destino, "w", encoding="utf-8") as f:
        f.write(selo("cobertura", f"{pct:.0f}%", cor(pct)))
    return pct


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(f"cobertura: {main(sys.argv[1], sys.argv[2]):.1f}%")
