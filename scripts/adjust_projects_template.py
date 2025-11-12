from pathlib import Path
import re


path = Path("templates/projects.html")
text = path.read_text(encoding="utf-8")

# Extract the existing description block.
textarea_marker = '<textarea id="createDescription"'
marker_index = text.find(textarea_marker)
if marker_index == -1:
    raise SystemExit("Description textarea not found.")

div_start = text.rfind("    <div", 0, marker_index)
div_end = text.find("</div>", marker_index)
if div_start == -1 or div_end == -1:
    raise SystemExit("Description block boundaries not found.")

div_end += len("</div>")
# Capture following newline(s)
while div_end < len(text) and text[div_end] in "\r\n":
    div_end += 1

description_block = text[div_start:div_end]

# Remove existing description block.
text = text[:div_start] + text[div_end:]

# Insert description block after project name div.
project_name_marker = '<input id="createProjectName"'
project_index = text.find(project_name_marker)
if project_index == -1:
    raise SystemExit("Project name input not found.")

project_div_end = text.find("</div>", project_index)
if project_div_end == -1:
    raise SystemExit("Project name div end not found.")
project_div_end += len("</div>")
# Include trailing newlines for proper spacing.
while project_div_end < len(text) and text[project_div_end] in "\r\n":
    project_div_end += 1

text = text[:project_div_end] + description_block + text[project_div_end:]

# Add max-width style to departments multi-select.
pattern = r'(<select id="createDepartments"[^>]*)(>)'
def add_style(match):
    opening = match.group(1)
    if 'style=' in opening:
        return match.group(0)
    return f'{opening} style="max-width: 260px;"{match.group(2)}'

text = re.sub(pattern, add_style, text, count=1)

path.write_text(text, encoding="utf-8")

