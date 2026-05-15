"""
Renders TopicPageData into a self-contained HTML file via Jinja2.
"""

from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape
from .schemas import TopicPageData


def render(page: TopicPageData) -> str:
    templates_dir = Path(__file__).parent.parent / "templates"
    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html"]),
    )
    template = env.get_template("topic_page.html")
    return template.render(page=page)
