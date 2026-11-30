import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape


QUERY = """
query($login: String!, $endCursor: String) {
  user(login: $login) {
    repositories(first: 100, after: $endCursor, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        languages(first: 100) {
          pagination: pageInfo { hasNextPage }
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def github_api(*args):
    return json.loads(subprocess.check_output(["gh", "api", *args], encoding="utf-8"))


def get_languages(login):
    pages = github_api("graphql", "--paginate", "--slurp", "-f", f"query={QUERY}", "-f", f"login={login}")
    totals = Counter()
    colors = {}
    for page in pages:
        for repo in page["data"]["user"]["repositories"]["nodes"]:
            languages = repo["languages"]
            for edge in languages["edges"]:
                language = edge["node"]
                if language["color"]:
                    colors[language["name"]] = language["color"]
            if languages["pagination"]["hasNextPage"]:
                totals.update(github_api(f"repos/{login}/{repo['name']}/languages"))
            else:
                totals.update({edge["node"]["name"]: edge["size"] for edge in languages["edges"]})
    return totals, colors


def draw_chart(totals, colors):
    languages = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    rows = max(1, (len(languages) + 1) // 2)
    width = 540
    height = 25 + rows * 22
    bar_x = 4
    bar_width = width - 2 * bar_x
    total_bytes = sum(totals.values())
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">',
        '<title id="title">Distribución de lenguajes en repositorios públicos propios</title>',
        '<style>',
        '  text { fill: #1f2328; font: 14px system-ui, sans-serif; }',
        '  .percent { fill: #57606a; font-variant-numeric: tabular-nums; }',
        '  @media (prefers-color-scheme: dark) {',
        '    text { fill: #e6edf3; }',
        '    .percent { fill: #9ca7b3; }',
        '  }',
        '</style>',
        f'<clipPath id="bar"><rect x="{bar_x}" y="4" width="{bar_width}" height="9" rx="4.5"/></clipPath>',
        '<g clip-path="url(#bar)">',
    ]
    legend = []
    position = bar_x
    for index, (name, size) in enumerate(languages):
        share = size / total_bytes
        segment_width = bar_width * share
        color = escape(colors.get(name, "#8c959f"))
        svg.append(f'<rect x="{position:.3f}" y="4" width="{segment_width:.3f}" height="9" fill="{color}"/>')
        position += segment_width

        column, row = divmod(index, rows)
        x = 8 + column * (width // 2)
        y = 35 + row * 22
        percent = "&lt;0,01" if share < 0.0001 else f"{share * 100:.2f}".replace(".", ",")
        legend.extend([
            f'<circle cx="{x}" cy="{y - 5}" r="4" fill="{color}"/>',
            f'<text x="{x + 11}" y="{y}">{escape(name)}</text>',
            f'<text class="percent" x="{x + 241}" y="{y}" text-anchor="end">{percent} %</text>',
        ])
    if not languages:
        legend.append('<text x="4" y="35">GitHub aún no detecta lenguajes.</text>')
    return "\n".join([*svg, "</g>", *legend, "</svg>", ""])


if __name__ == "__main__":
    totals, colors = get_languages(sys.argv[1])
    Path(sys.argv[2]).write_text(draw_chart(totals, colors), encoding="utf-8")
