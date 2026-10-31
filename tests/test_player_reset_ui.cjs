const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const source = readFileSync(path.join(root, "public/admin.js"), "utf8");
const html = readFileSync(path.join(root, "public/admin.html"), "utf8");
const template = html.match(/<script id="admin-template-profiles-table"[^>]*>([\s\S]*?)<\/script>/)[1];
const actionTemplate = html.match(/<script id="admin-template-table-action"[^>]*>([\s\S]*?)<\/script>/)[1];
const helpers = source.slice(
  source.indexOf("    function buildingImpactMarkup("),
  source.indexOf("    async function apiRequest(")
);
const renderer = source.slice(
  source.indexOf("    function renderProfiles("),
  source.indexOf("    async function loadProfiles(")
);

function createHarness(adminProfile) {
  const elements = new Map();
  function element(selector) {
    if (!elements.has(selector)) elements.set(selector, { innerHTML: "", attrs: {} });
    return elements.get(selector);
  }
  function $(selector) {
    const target = element(selector);
    return {
      html(value) {
        target.innerHTML = value;
        return this;
      },
      attr(name, value) {
        target.attrs[name] = value;
        return this;
      },
      prop(name, value) {
        target[name] = value;
        return this;
      },
      text(value) {
        target.textContent = value;
        return this;
      },
    };
  }
  class SafeString {
    constructor(value) {
      this.value = value;
    }
    toString() {
      return this.value;
    }
  }
  const state = {
    $,
    Handlebars: { SafeString },
    adminProfile,
    profilesById: new Map(),
    roleNames: { 1: "Normal user", 2: "Moderator", 3: "Admin" },
    profilePages: 1,
    renderTemplate: (templateId, data = {}) => JSON.stringify({ templateId, data }),
  };
  vm.createContext(state);
  vm.runInContext(`${helpers}\n${renderer}`, state);
  return { state, element };
}

test("admin profile table only offers password reset for other local accounts", () => {
  const { state, element } = createHarness({ id: "admin", profile_role: 3 });
  state.renderProfiles({
    items: [
      { id: "admin", display_name: "Admin", login_email: "admin@example.com", profile_role: 3, has_local_password: true },
      { id: "local", display_name: "Local player", login_email: "local@example.com", profile_role: 1, has_local_password: true },
      { id: "google", display_name: "Google player", login_email: "google@example.com", google_sub: "google-sub", profile_role: 1, has_local_password: false },
    ],
    page: 1,
    pages: 1,
    total: 3,
  });

  const rows = JSON.parse(element("#playersTableBody").innerHTML).data.items;
  assert.equal(rows[0].resetPasswordAction, "");
  assert.equal(JSON.parse(rows[1].resetPasswordAction.value).data.actionLabel, "Reset password");
  assert.equal(rows[1].signInMethod, "Email / local");
  assert.equal(rows[2].resetPasswordAction, "");
  assert.equal(rows[2].signInMethod, "Google");
  assert.match(template, /class="table-action btn-secondary"[^>]*data-open-player/);
  assert.match(actionTemplate, /class="table-action {{actionClass}}/);
  assert.match(template, /{{{resetPasswordAction}}}/);
  assert.equal(element("#playerPaginationInfo").textContent, "Page 1 of 1 · 3 profiles");
  assert.equal(element("#playerPrevious").disabled, true);
  assert.equal(element("#playerNext").disabled, true);
});

test("moderators never receive password reset actions", () => {
  const { state, element } = createHarness({ id: "moderator", profile_role: 2 });
  state.renderProfiles({
    items: [{
      id: "local",
      display_name: "Local player",
      login_email: "local@example.com",
      profile_role: 1,
      has_local_password: true,
    }],
    page: 2,
    pages: 3,
    total: 27,
  });

  const [row] = JSON.parse(element("#playersTableBody").innerHTML).data.items;
  assert.equal(row.resetPasswordAction, "");
  assert.equal(element("#playerPaginationInfo").textContent, "Page 2 of 3 · 27 profiles");
  assert.equal(element("#playerPrevious").disabled, false);
  assert.equal(element("#playerNext").disabled, false);
});

test("player pagination requests ten profiles and wires previous/next controls", () => {
  assert.match(source, /const profilePageSize = 10/);
  assert.match(source, /page_size: String\(profilePageSize\)/);
  assert.match(source, /\$\('#playerPrevious'\)\.on\('click'/);
  assert.match(source, /\$\('#playerNext'\)\.on\('click'/);
  assert.match(html, /id="playerPaginationInfo"/);
  assert.match(html, /id="playerPrevious"[^>]*disabled/);
  assert.match(html, /id="playerNext"[^>]*disabled/);
});
