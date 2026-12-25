from .electronic_parts import domains, email, files, ip, social, urls


def rules():
    return (
        *domains.rules(),
        *email.rules(),
        *ip.rules(),
        *urls.rules(),
        *files.rules(),
        *social.rules(),
    )
