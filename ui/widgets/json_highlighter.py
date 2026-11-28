from PyQt6.QtGui import QColor, QSyntaxHighlighter

from core.parsers.inspector import TOKEN
from ui.theme import COLORS


class JsonHighlighter(QSyntaxHighlighter):
    def highlightBlock(self, text: str) -> None:
        if len(text) > 8192:
            return
        offset = end = 0
        for match in TOKEN.finditer(text):
            token = match[0]
            offset += len(text[end:match.start()].encode("utf-16-le")) // 2
            length = len(token.encode("utf-16-le")) // 2
            if token.startswith('"'):
                tail = match.end()
                while tail < len(text) and text[tail].isspace():
                    tail += 1
                color = "key" if text[tail:tail + 1] == ":" else "string"
            else:
                color = "number" if token[0] in "-0123456789" else None
            if color:
                self.setFormat(offset, length, QColor(COLORS[color]))
            offset += length
            end = match.end()
