function createJQueryMock(findElement) {
  function $(selector) {
    const elements = typeof selector === "string"
      ? selector.split(",").map(part => findElement(part.trim().slice(1))).filter(Boolean)
      : [selector].filter(Boolean);
    const element = elements[0];
    const collection = {
      0: element,
      length: elements.length,
      append(...children) {
        elements.forEach(item => children.forEach(child => item.append(child)));
        return collection;
      },
      empty() {
        elements.forEach(item => item.replaceChildren());
        return collection;
      },
      html(value) {
        if (arguments.length === 0) return element?.innerHTML ?? "";
        elements.forEach(item => { item.innerHTML = String(value ?? ""); });
        return collection;
      },
      prop(name, value) {
        if (arguments.length === 1) return element?.[name];
        elements.forEach(item => { item[name] = value; });
        return collection;
      },
      text(value) {
        if (arguments.length === 0) return element?.textContent ?? "";
        elements.forEach(item => { item.textContent = String(value ?? ""); });
        return collection;
      },
      val(value) {
        if (arguments.length === 0) return element?.value;
        elements.forEach(item => { item.value = value; });
        return collection;
      },
      attr(name, value) {
        if (arguments.length === 1) return element?.getAttribute(name);
        elements.forEach(item => { item.setAttribute(name, value); });
        return collection;
      },
    };
    return collection;
  }
  $.escapeSelector = value => value;
  return $;
}

module.exports = { createJQueryMock };
