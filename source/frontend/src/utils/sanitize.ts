import DOMPurify from "dompurify";

let stripExtraDataAttrs = false;

DOMPurify.addHook("afterSanitizeAttributes", (node) => {
  if (!stripExtraDataAttrs || !node.attributes) return;
  for (const attr of Array.from(node.attributes)) {
    if (attr.name.startsWith("data-") && attr.name !== "data-media-id") {
      node.removeAttribute(attr.name);
    }
  }
});

export function sanitizeHtml(rawHtml: string): string {
  stripExtraDataAttrs = true;
  try {
    return DOMPurify.sanitize(rawHtml, {
    ALLOWED_TAGS: ["a", "b", "blockquote", "br", "code", "div", "em", "i", "img", "li", "ol", "p", "pre", "strong", "ul"],
    ALLOWED_ATTR: ["src", "alt", "data-media-id", "href", "title", "target"],
    ALLOWED_URI_REGEXP: /^(?:https?:|\/)/i,
    ALLOW_DATA_ATTR: true,
    });
  } finally {
    stripExtraDataAttrs = false;
  }
}

DOMPurify.addHook("afterSanitizeAttributes", (node) => {
  if (node.tagName === "A") {
    node.setAttribute("rel", "noopener noreferrer");
  }
});
