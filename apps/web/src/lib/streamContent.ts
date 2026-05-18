/** 从流式 JSON 片段中提取尚未闭合的 content 字段正文（用于打字机展示） */
export function extractPartialChapterContent(jsonBuffer: string): string {
  const key = '"content"';
  const idx = jsonBuffer.indexOf(key);
  if (idx === -1) return "";

  let i = idx + key.length;
  while (i < jsonBuffer.length && /[\s:]/.test(jsonBuffer[i])) i += 1;
  if (jsonBuffer[i] !== '"') return "";
  i += 1;

  let out = "";
  while (i < jsonBuffer.length) {
    const c = jsonBuffer[i];
    if (c === "\\" && i + 1 < jsonBuffer.length) {
      const next = jsonBuffer[i + 1];
      switch (next) {
        case "n":
          out += "\n";
          break;
        case "r":
          out += "\r";
          break;
        case "t":
          out += "\t";
          break;
        case '"':
          out += '"';
          break;
        case "\\":
          out += "\\";
          break;
        default:
          out += next;
      }
      i += 2;
      continue;
    }
    if (c === '"') break;
    out += c;
    i += 1;
  }
  return out;
}

export function plainTextToEditorHtml(text: string): string {
  if (!text) return "<p></p>";
  const escaped = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
  return `<p>${escaped.replace(/\n\n/g, "</p><p>").replace(/\n/g, "<br>")}</p>`;
}
