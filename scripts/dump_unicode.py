from pathlib import Path


def dump(path: str, var_name: str) -> None:
    text = Path(path).read_text(encoding="utf-8")
    escaped = text.encode("unicode_escape").decode().replace('"', r"\"")
    output = f'{var_name} = decode(r"""{escaped}""")\n'
    print(output)


if __name__ == "__main__":
    dump("templates/project_detail.html", "PROJECT_DETAIL_HTML")
    dump("templates/projects_edit.html", "PROJECTS_EDIT_HTML")
    dump("templates/system_owners.html", "SYSTEM_OWNERS_HTML")
