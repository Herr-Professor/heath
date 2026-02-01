/**
 * Overlays - Premium F1 Broadcast Overlays
 * Handles: Race warnings, safety car banners, race director messages, driver comparisons
 */

export class Overlays {
    constructor(container) {
        this.container = container;
        this.activeOverlays = [];

        // Ensure container exists relative to app
        if (!this.container) {
            console.error('Overlay container not found');
            return;
        }

        this._injectStyles();
    }

    _injectStyles() {
        // Dynamic styles if needed, though mostly handled in components.css
    }

    /**
     * Show a Race Director message (e.g. "Turn 3 Incident", "Penalty")
     */
    showRaceDirectorMessage(title, message, type = 'info') {
        const el = document.createElement('div');
        el.className = 'rd-overlay animate-slide-in-right';

        el.innerHTML = `
            <div class="rd-header">
                <span class="rd-icon">FIA</span>
                <span class="rd-title">RACE CONTROL</span>
            </div>
            <div class="rd-content">
                <div class="rd-message-title">${title}</div>
                <div class="rd-message-body">${message}</div>
            </div>
        `;

        this.container.appendChild(el);

        // Auto remove
        setTimeout(() => {
            el.classList.add('animate-slide-out-right');
            setTimeout(() => el.remove(), 500);
        }, 5000);
    }

    /**
     * Show Safety Car / VSC Banner
     */
    updateSafetyCarStatus(state) {
        // This is handled via specific element in index.html, 
        // but we could centralize it here if we refactor main.js
    }

    /**
     * Show Driver Comparison Stats
     */
    showDriverComparison(driver1, driver2) {
        // TODO: Implement comparison view
    }
}
