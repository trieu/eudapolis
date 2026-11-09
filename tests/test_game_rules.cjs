const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { createJQueryMock } = require("./helpers/dom_jquery_mock.cjs");

const source = readFileSync(path.join(__dirname, "../public/app.js"), "utf8");
const rulesCode = source.slice(
  source.indexOf("    let gameRulesRequest = 0;"),
  source.indexOf("    // ── City map view")
);

function createHarness() {
  function textNode(text) {
    return { nodeType: 3, textContent: text };
  }
  function node(tag) {
    const element = {
      nodeType: 1, tagName: tag.toUpperCase(), childNodes: [], attributes: {}, hidden: false,
      append(child) { this.childNodes.push(child); },
      replaceChildren(...children) { this.childNodes = children; },
      setAttribute(name, value) { this.attributes[name] = value; },
      getAttribute(name) { return this.attributes[name] ?? null; },
      hasAttribute(name) { return Object.hasOwn(this.attributes, name); },
      get children() { return this.childNodes.filter(child => child.nodeType === 1); },
      get textContent() { return this.childNodes.map(child => child.textContent).join(""); },
      set textContent(value) { this.childNodes = [textNode(value)]; },
    };
    if (tag === "template") {
      element.content = node("fragment");
      Object.defineProperty(element, "innerHTML", {
        set(html) {
          const stack = [element.content];
          for (const token of html.match(/<[^>]+>|[^<]+/g) || []) {
            if (token.startsWith("</")) {
              stack.pop();
            } else if (token.startsWith("<")) {
              const match = /^<(\w+)([^>]*)>/.exec(token);
              if (!match) continue;
              const child = node(match[1]);
              for (const attribute of match[2].matchAll(/([\w-]+)="([^"]*)"/g)) {
                child.setAttribute(attribute[1], attribute[2]);
              }
              stack.at(-1).append(child);
              if (!["img", "br", "hr", "input"].includes(match[1])) stack.push(child);
            } else {
              stack.at(-1).append(textNode(token));
            }
          }
        },
      });
    }
    return element;
  }
  const elements = new Map([
    ["game-rules-dialog", { open: true }],
    ["game-rules-status", node("p")],
    ["game-rules-retry", node("button")],
    ["game-rules-content", node("div")],
  ]);
  const errors = [];
  const state = {
    language: "en",
    document: { createElement: node, createDocumentFragment: () => node("fragment"), createTextNode: textNode },
    Node: { TEXT_NODE: 3, ELEMENT_NODE: 1 }, URL,
    $: createJQueryMock(id => elements.get(id)),
    currentLanguage: () => state.language,
    translate: (key, values) => values ? `${key}:${values.error}` : key,
    console: { error: (...args) => errors.push(args), warn() {} },
    window: { location: { href: "https://example.test/" }, marked: {
      parse: markdown => `<h2>${markdown.split(/\r?\n/)[0].replace(/^## /, "")}</h2>`,
    } },
  };
  vm.createContext(state);
  vm.runInContext(rulesCode, state);
  return { state, elements, errors };
}

test("uses marked.parse and permits formatting while stripping unsafe markup and URLs", () => {
  const { state, elements } = createHarness();
  let input;
  state.window.marked.parse = markdown => {
    input = markdown;
    return '<h2>Heading</h2><p><strong>Bold</strong> <em>italic</em></p><script>danger</script><img src=x onerror=alert(1)><p><a href="javascript:alert(1)">bad</a><a href="https://example.com/">good</a></p>';
  };
  state.renderGameRules("## Heading\n\n**Bold** *italic*");
  const content = elements.get("game-rules-content");
  assert.equal(input, "## Heading\n\n**Bold** *italic*");
  assert.deepEqual(content.children.map(child => child.tagName), ["H3", "P", "P"]);
  assert.deepEqual(content.children[1].children.map(child => child.tagName), ["STRONG", "EM"]);
  assert.equal(content.children[2].children[0].getAttribute("href"), null);
  assert.equal(content.children[2].children[1].getAttribute("href"), "https://example.com/");
  assert.equal(content.textContent.includes("danger"), false);
});

test("renders local game guide screenshots and rejects external image sources", () => {
  const { state, elements } = createHarness();
  state.window.marked.parse = () =>
    '<p><img src="screenshots/01-learning-library-energy-vi.png" alt="Thư viện học tập"></p>' +
    '<img src="https://example.com/image.png" alt="External">' +
    '<img src="screenshots/../../secret.png" alt="Traversal">';
  state.renderGameRules("![Thư viện học tập](screenshots/01-learning-library-energy-vi.png)");
  const content = elements.get("game-rules-content");
  const image = content.children[0].children[0];
  assert.equal(image.tagName, "IMG");
  assert.equal(image.getAttribute("src"), "/api/game-rules-assets/01-learning-library-energy-vi.png");
  assert.equal(image.getAttribute("alt"), "Thư viện học tập");
  assert.equal(image.getAttribute("loading"), "lazy");
  assert.equal(content.children.length, 1);
});

test("passes both real guides to marked.parse", () => {
  const { state, elements } = createHarness();
  const parsed = [];
  state.window.marked.parse = markdown => {
    parsed.push(markdown);
    return "<h2>Guide</h2><p>Text</p><ol><li>Strategy</li></ol>";
  };
  for (const language of ["en", "vi"]) {
    const markdown = readFileSync(path.join(__dirname, `../data/game_rules/${language}.md`), "utf8");
    state.renderGameRules(markdown);
    const children = elements.get("game-rules-content").children;
    assert.deepEqual(children.map(child => child.tagName), ["H3", "P", "OL"]);
    assert.equal(parsed.at(-1), markdown);
  }
});

test("loads the current language and exposes retry on failure", async () => {
  const { state, elements, errors } = createHarness();
  state.language = "vi";
  state.fetch = async (url, options) => {
    assert.equal(url, "/api/game-rules?language=vi");
    assert.equal(options.cache, "no-store");
    return { ok: true, text: async () => "## Hướng dẫn\n\nNội dung" };
  };
  await state.loadGameRules();
  assert.equal(elements.get("game-rules-content").children[0].textContent, "Hướng dẫn");
  assert.equal(elements.get("game-rules-status").textContent, "");
  assert.equal(elements.get("game-rules-retry").hidden, true);
  state.fetch = async () => ({ ok: false, status: 404 });
  await state.loadGameRules();
  assert.equal(elements.get("game-rules-status").textContent, "rulesLoadError:HTTP 404");
  assert.equal(elements.get("game-rules-retry").hidden, false);
  assert.equal(errors.length, 1);
});

test("ignores a stale response after the language changes", async () => {
  const { state, elements } = createHarness();
  let resolveFirst;
  state.fetch = () => new Promise(resolve => { resolveFirst = resolve; });
  const first = state.loadGameRules();
  state.language = "vi";
  state.fetch = async () => ({ ok: true, text: async () => "## Tiếng Việt" });
  await state.loadGameRules();
  resolveFirst({ ok: true, text: async () => "## English" });
  await first;
  assert.equal(elements.get("game-rules-content").children[0].textContent, "Tiếng Việt");
});

test("reports empty guides and ignores responses after closing the dialog", async () => {
  const { state, elements } = createHarness();
  state.fetch = async () => ({ ok: true, text: async () => "  \n" });
  await state.loadGameRules();
  assert.equal(elements.get("game-rules-status").textContent, "rulesLoadError:Game rules are empty.");
  assert.equal(elements.get("game-rules-retry").hidden, false);

  let resolveResponse;
  state.fetch = () => new Promise(resolve => { resolveResponse = resolve; });
  const request = state.loadGameRules();
  elements.get("game-rules-dialog").open = false;
  resolveResponse({ ok: true, text: async () => "## Guide" });
  await request;
  assert.equal(elements.get("game-rules-content").children.length, 0);
});

test("reports a missing Markdown parser and offers retry", async () => {
  const { state, elements } = createHarness();
  state.window.marked = undefined;
  state.fetch = async () => ({ ok: true, text: async () => "## Guide" });
  await state.loadGameRules();
  assert.equal(elements.get("game-rules-status").textContent, "rulesLoadError:Markdown parser is unavailable.");
  assert.equal(elements.get("game-rules-retry").hidden, false);
});
