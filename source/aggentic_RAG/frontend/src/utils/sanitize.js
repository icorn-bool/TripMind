import DOMPurify from "dompurify";

/**
 * 消毒 HTML 字符串，防止 XSS 攻击
 * 用于所有 v-html 渲染场景（marked.parse 输出等）
 */
export function sanitize(html) {
  return DOMPurify.sanitize(html, {
    ALLOWED_TAGS: [
      "h1", "h2", "h3", "h4", "h5", "h6",
      "p", "br", "hr",
      "ul", "ol", "li",
      "table", "thead", "tbody", "tr", "th", "td",
      "blockquote", "pre", "code",
      "strong", "em", "b", "i", "u", "s", "del",
      "a", "img",
      "div", "span",
      "details", "summary",
    ],
    ALLOWED_ATTR: ["href", "src", "alt", "title", "class", "id", "target", "colspan", "rowspan"],
    ALLOW_DATA_ATTR: false,
  });
}
