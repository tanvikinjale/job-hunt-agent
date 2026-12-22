from jobhunt.utils import contains_term, html_to_text, supported_by


def test_contains_term_handles_symbols():
    assert contains_term("Strong C++ and Node.js skills", "C++")
    assert contains_term("Strong C++ and Node.js skills", "nodejs")
    assert not contains_term("JavaScript developer", "Java")
    assert contains_term("CI/CD pipelines", "CI/CD")


def test_supported_by_aliases():
    assert supported_by("set up a GitHub Actions pipeline", "CI/CD")
    assert not supported_by("set up a GitHub Actions pipeline", "Kubernetes")


def test_html_to_text():
    assert html_to_text("&lt;ul&gt;&lt;li&gt;React&lt;/li&gt;&lt;/ul&gt;").strip() == "- React"
