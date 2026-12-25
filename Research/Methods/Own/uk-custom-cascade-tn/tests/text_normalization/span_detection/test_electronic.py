import pytest

from uk_custom_cascade_tn.normalization.span_detection import (
    DetectionInput,
    ExecutionStatus,
    create_default_detector,
)


def _result(text, **kwargs):
    result = create_default_detector().detect(DetectionInput(text, **kwargs))
    assert result.status is ExecutionStatus.SUCCESS
    assert result.source_text == text
    assert result.graph.validate().valid
    return result


def _surfaces(text, form, **kwargs):
    result = _result(text, **kwargs)
    return [
        candidate.text
        for candidate in result.get_candidates()
        if any(
            hypothesis.is_candidate and hypothesis.attributes["form"] == form
            for hypothesis in candidate.hypotheses
        )
    ]


@pytest.mark.parametrize(
    "domain",
    (
        "example.com",
        "support.example.ua",
        "www2.example.net",
        "a-b.example",
        "пошта.example",
        "xn--e1afmkfd.example",
    ),
)
def test_domain_composition(domain):
    assert _surfaces(f"Адреса ({domain}), далі.", "domain_name") == [domain]


@pytest.mark.parametrize(
    "text", ("слово. Речення", "report.csv", "example..com", "-example.com", "example.com-")
)
def test_domain_near_misses(text):
    assert _surfaces(text, "domain_name") == []


def test_domain_hard_boundary_and_protection():
    assert _surfaces("example.com", "domain_name", hard_boundaries=(7,)) == []
    assert _surfaces("example.com", "domain_name", protected_ranges=((7, 8),)) == []


@pytest.mark.parametrize(
    "address",
    (
        "user.name+tag@example.com",
        "user2+test+00@sub.example.ua",
        "a_b-01@example.net",
        "пошта@example.com",
        "user@пошта.example",
        "A.B@example.org",
        "007@example.com",
    ),
)
def test_complete_email_uses_local_and_host_parts(address):
    assert _surfaces(f"Адреса ({address}), далі.", "email") == [address]


@pytest.mark.parametrize(
    "text",
    (
        "user @example.com",
        "a..b@example.org",
        "user@@example.com",
        "@example.com",
        "info@example..com",
        "a@b",
        "a+@example.net",
    ),
)
def test_email_near_misses(text):
    assert _surfaces(text, "email") == []


@pytest.mark.parametrize(
    ("surface", "form"),
    (
        ("192.168.0.1", "ipv4"),
        ("192.000.002.010", "ipv4"),
        ("2001:db8::1", "ipv6"),
        ("::1", "ipv6"),
        ("2001:db8:0:1::", "ipv6"),
        ("2001:0db8:0000:0000:0000:0000:0000:0001", "ipv6"),
        ("::ffff:192.0.2.10", "ipv6"),
        ("[2001:db8::1]:443", "ip_endpoint"),
        ("192.0.2.0/24", "ip_prefix"),
        ("2001:db8::/32", "ip_prefix"),
        ("info@[192.0.2.10]", "email"),
    ),
)
def test_ip_composition(surface, form):
    assert _surfaces(f"Адреса {surface}, далі.", form) == [surface]


@pytest.mark.parametrize(
    ("text", "form"),
    (
        ("192.0.2.999", "ipv4"),
        ("192..2.10", "ipv4"),
        ("192.0.2.10.5", "ipv4"),
        ("1.2. 3.4", "ipv4"),
        ("2001:db8:::1", "ipv6"),
        ("2001::db8::1", "ipv6"),
        ("2001:db8::G", "ipv6"),
        ("00:12:34", "ipv6"),
    ),
)
def test_ip_near_misses(text, form):
    assert _surfaces(text, form) == []


@pytest.mark.parametrize(
    "authority",
    (
        "https://example.com",
        "FTP://example.org:8080",
        "https://192.168.0.1:80",
        "https://[2001:db8::1]:8443",
        "http://localhost",
        "https://пошта.example",
    ),
)
def test_url_authority_composition(authority):
    assert _surfaces(f"({authority}).", "url_authority") == [authority]


@pytest.mark.parametrize(
    "text", ("https:/example.com", "http://", "https://example..com", "http://example.com:99999")
)
def test_url_authority_near_misses(text):
    assert _surfaces(text, "url_authority") == []


@pytest.mark.parametrize(
    ("surface", "form"),
    (
        ("https://example.com/a_(b)", "url_path"),
        ("https://example.com/a(b[c])", "url_path"),
        ("https://example.com/a,b;c", "url_path"),
        ("https://example.com/%D0%90%20B", "url_path"),
        ("https://example.com/дані/звіт", "url_path"),
        ("example.com/a//b", "url_path"),
        ("https://[2001:db8::1]:8443/help", "url_path"),
        ("https://example.com/?", "url_query"),
        ("https://example.com/search?q=uk&sort=asc", "url_query"),
        ("https://example.com/path?empty=&flag", "url_query"),
        ("https://example.com/help?q=tts#top", "url_fragment"),
        ("https://example.com/#новини", "url_fragment"),
    ),
)
def test_url_tail_keeps_internal_punctuation_and_excludes_sentence_punctuation(surface, form):
    text = f"Адреса ({surface}), далі."
    assert _surfaces(text, form) == [surface]
    if form != "url_path":
        assert _surfaces(text, "url_path") == []
    assert _surfaces(text, "url_authority") == []


def test_url_unmatched_closers_ellipsis_and_bad_escapes_end_the_candidate():
    host = "https://example.com"
    assert _surfaces(f"{host}/a)...", "url_path") == [f"{host}/a"]
    assert _surfaces(f"{host}/a...", "url_path") == [f"{host}/a"]
    assert _surfaces(f"{host}/a.)", "url_path") == [f"{host}/a"]
    assert _surfaces(f"{host}/%ZZ", "url_path") == [f"{host}/"]
    assert _surfaces(f"{host}/a(b", "url_path") == []


def test_query_parameter_and_value_separators_have_provenance():
    result = _result("https://example.com/?q=uk&sort=asc")
    ids = {item.rule_id for item in result.graph.derivations.values()}
    assert "common.url_query_parameter_separator_prefix" in ids
    assert "common.url_query_value_separator_prefix" in ids


def test_url_does_not_cross_protected_tail():
    host = "https://example.com"
    assert _surfaces(f"{host}/a", "url_path", protected_ranges=((len(host), len(host) + 1),)) == []
    assert _surfaces(f"{host}/a", "url_authority", hard_boundaries=(len(host),)) == [host]


@pytest.mark.parametrize(
    "path",
    (
        "./archive/03.txt",
        "../дані/звіт_(1).txt",
        "../../archive/2026/report.csv",
        "/var/log/app.log",
        "~/data/report.csv",
        r"C:\data\report.csv",
        r".\data\report.csv",
        r"\\server\share\report.csv",
        "file:///tmp/report.csv",
        "file://server/share/report.csv",
        "file:///C:/data/report.csv",
        "./.env",
        "./data/a__b--c.txt",
        "./data/report..csv",
    ),
)
def test_file_path_roots_and_balanced_punctuation(path):
    assert _surfaces(f"Відкрийте ({path}), будь ласка.", "file_path") == [path]


@pytest.mark.parametrize(
    "text", ("і/або", "3/8", "report.csv", "https://example.com/a", "./ data.txt")
)
def test_ordinary_text_and_other_slashes_are_not_file_paths(text):
    assert _surfaces(text, "file_path") == []


@pytest.mark.parametrize(
    ("text", "form"),
    (
        ("@username", "social_handle"),
        ("@user_007", "social_handle"),
        ("@first.last", "social_handle"),
        ("@δοκιμή", "social_handle"),
        ("#topic", "hashtag"),
        ("#новини_дня", "hashtag"),
        ("#42", "hashtag"),
        ("#🌿новини", "hashtag"),
        ("#❤️дані", "hashtag"),
    ),
)
def test_social_tokens_keep_their_marker_and_exclude_sentence_punctuation(text, form):
    assert _surfaces(f"Перегляньте ({text}).", form) == [text]


def test_social_markers_respect_email_url_and_protected_context():
    assert _surfaces("user@example.com", "social_handle") == []
    assert _surfaces("https://example.com/#topic", "hashtag") == []
    assert _surfaces("текст @@user і ##topic", "social_handle") == []
    assert _surfaces("текст @@user і ##topic", "hashtag") == []
    assert _surfaces("текст @ user / # topic", "social_handle") == []
    assert _surfaces("@username", "social_handle", hard_boundaries=(1,)) == []
    assert _surfaces("#topic", "hashtag", protected_ranges=((1, 6),)) == []
