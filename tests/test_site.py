"""Search metadata: sitemap and schema.org Person microdata, with pages kept script-free."""
import re
import unittest

from support import config, render, rp


class SiteMetadata(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = config()
        cls.out, _ = render(cls.cfg)

    def page(self, rel):
        return self.out[rp.ROOT / rel]

    def test_sitemap_lists_exactly_the_pages(self):
        locs = re.findall(r"<loc>([^<]+)</loc>", self.page("site/sitemap.xml"))
        base = self.cfg["site"]["url"]
        self.assertEqual(sorted(locs), sorted([base, base + "projects/alpha-tracker/", base + "projects/lumen-notes/"]))
        pages = [p for p in self.out if p.name == "index.html" and self.out[p] is not None]
        self.assertEqual(len(locs), len(pages))

    def test_person_microdata(self):
        home = self.page("site/index.html")
        self.assertIn('<main itemscope itemtype="https://schema.org/Person">', home)
        self.assertIn(f'<h1 itemprop="name">{self.cfg["name"]}</h1>', home)
        self.assertIn('itemprop="description"', home)
        self.assertIn(f'<link itemprop="url" href="{self.cfg["site"]["url"]}">', home)
        same = re.findall(r'itemprop="sameAs" href="([^"]+)"', home)
        self.assertEqual(sorted(same), sorted([f"https://github.com/{self.cfg['user']}"]
                                              + [e["url"] for e in self.cfg["connect"]]))

    def test_case_pages_have_no_person_scope(self):
        self.assertNotIn("itemscope", self.page("site/projects/alpha-tracker/index.html"))

    def test_no_scripts(self):
        for path, content in self.out.items():
            if path.suffix == ".html":
                self.assertNotIn("<script", content.lower(), path.name)


if __name__ == "__main__":
    unittest.main()
