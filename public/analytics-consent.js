/**
 * Bind the analytics consent policy to the first-visit prompt and account setting.
 */
export class AnalyticsConsentController {
  constructor({ analytics, banner, checkbox, allowButton, declineButton, focusTarget, onChange }) {
    const hasOnChange = onChange !== undefined && onChange !== null;
    if (!analytics || typeof analytics.setConsent !== "function" ||
        typeof analytics.getConsent !== "function" ||
        typeof analytics.getConsentChoice !== "function" ||
        typeof analytics.subscribeConsent !== "function" ||
        !banner || !checkbox || !allowButton || !declineButton || !focusTarget ||
        (hasOnChange && typeof onChange !== "function")) {
      throw new Error("AnalyticsConsentController is missing a required dependency.");
    }

    this.analytics = analytics;
    this.banner = banner;
    this.checkbox = checkbox;
    this.focusTarget = focusTarget;
    this.onChange = hasOnChange ? onChange : null;

    this.checkbox.addEventListener("change", () => this.setConsent(this.checkbox.checked));
    allowButton.addEventListener("click", () => this.setConsent(true));
    declineButton.addEventListener("click", () => this.setConsent(false));
    this.analytics.subscribeConsent(granted => {
      const returnFocus = !this.banner.hidden && this.banner.contains(this.banner.ownerDocument.activeElement);
      this.render();
      if (returnFocus && this.banner.hidden) this.focusTarget.focus({ preventScroll: true });
      this.onChange?.(granted);
    });
    this.render();
  }

  /** Apply and persist an explicit consent choice. */
  setConsent(granted) {
    if (typeof granted !== "boolean") {
      throw new TypeError("Analytics consent choice must be a boolean.");
    }

    this.analytics.setConsent(granted);
    this.render();
  }

  render() {
    this.checkbox.checked = this.analytics.getConsent();
    this.banner.hidden = this.analytics.getConsentChoice() !== null;
  }
}
