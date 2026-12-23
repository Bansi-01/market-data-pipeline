"""Temporary script: print titles of 5 AI papers from OpenAlex via pyalex."""

from pyalex import Works

papers = Works().search("artificial intelligence").get(per_page=5)

for i, paper in enumerate(papers, start=1):
    print(f"{i}. {paper['title']}")
