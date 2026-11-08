/** Manage optional background music and its local playback preference. */
export class BackgroundMusic {
  constructor({ audio, button, status, document, storage, translate }) {
    if (!audio || !button || !status) {
      throw new Error("Background music controls are missing.");
    }
    this.audio = audio;
    this.button = button;
    this.status = status;
    this.document = document;
    this.storage = storage;
    this.translate = translate;
    this.enabled = true;
    this.ready = false;
    this.blocked = false;
    this.failed = false;
    this.pending = null;
    this.playVersion = 0;
    this.audio.volume = 0.25;
    try {
      this.enabled = this.storage().getItem("eudapolis.music") !== "off";
    } catch (error) {
      console.warn("Could not read the music preference:", error);
    }
    this.button.addEventListener("click", () => this.toggle());
    for (const event of ["pointerdown", "keydown"]) {
      this.document.addEventListener(event, event => {
        if (!this.button.contains(event.target)) void this.play();
      });
    }
    this.document.addEventListener("visibilitychange", () => {
      if (this.document.hidden) this.pause();
      else if (this.ready) void this.play();
    });
    this.audio.addEventListener("error", () => {
      if (!this.enabled) return;
      this.failed = true;
      console.error("Background music could not be loaded:", this.audio.error);
      this.render();
    });
    this.render();
  }

  /** Update the button and accessible status after playback or locale changes. */
  render() {
    const label = !this.enabled ? "musicTurnOn"
      : this.blocked ? "musicStart" : "musicTurnOff";
    const state = !this.enabled ? "musicOff"
      : this.failed ? "musicUnavailable"
      : !this.ready ? "musicWaiting"
      : this.audio.paused ? "musicReady" : "musicOn";
    this.button.setAttribute("aria-pressed", String(this.enabled));
    this.button.setAttribute("aria-label", this.translate(label));
    this.button.title = this.translate(label);
    this.button.querySelector("i").className = this.enabled
      ? "bi bi-volume-up-fill" : "bi bi-volume-mute-fill";
    this.status.textContent = this.translate(state);
  }

  /** Change the player's music preference and start or pause playback. */
  toggle() {
    if (this.enabled && this.blocked) {
      this.blocked = false;
      void this.play();
      this.render();
      return;
    }
    this.enabled = !this.enabled;
    this.failed = false;
    this.blocked = false;
    try {
      this.storage().setItem("eudapolis.music", this.enabled ? "on" : "off");
    } catch (error) {
      console.warn("Could not save the music preference:", error);
    }
    if (this.enabled) void this.play();
    else this.pause();
    this.render();
  }

  /** Pause playback and invalidate any pending play request. */
  pause() {
    this.playVersion += 1;
    this.pending = null;
    this.audio.pause();
  }

  /** Start music automatically after the game map is ready. */
  setReady() {
    if (this.ready) return;
    this.ready = true;
    void this.play();
    this.render();
  }

  /** Attempt playback when ready, or retry after a gesture if blocked. */
  async play() {
    if (!this.ready || !this.enabled || this.failed || this.document.hidden ||
        !this.audio.paused || this.pending) {
      return;
    }
    const version = ++this.playVersion;
    try {
      this.pending = this.audio.play();
      await this.pending;
      if (!this.enabled || this.document.hidden) {
        this.audio.pause();
      } else if (version === this.playVersion) {
        this.failed = false;
        this.blocked = false;
      }
    } catch (error) {
      if (version === this.playVersion && this.enabled && !this.document.hidden) {
        this.blocked = error?.name === "NotAllowedError";
        this.failed = !this.blocked;
        console.warn("Background music could not start:", error);
      }
    } finally {
      if (version === this.playVersion) this.pending = null;
      this.render();
    }
  }
}
