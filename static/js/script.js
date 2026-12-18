/**
 * CarePoint Hospital Management System — Client-side Scripts
 */

(function () {
    // 1. Attach CSRF token automatically to same-origin mutating fetch() requests
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";
    if (csrfToken && window.fetch) {
        const originalFetch = window.fetch.bind(window);
        window.fetch = function (input, init) {
            const opts = Object.assign({}, init || {});
            const method = (opts.method || "GET").toUpperCase();
            if (["POST", "PUT", "DELETE", "PATCH"].includes(method)) {
                const headers = new Headers(opts.headers || {});
                if (!headers.has("X-CSRFToken")) {
                    headers.set("X-CSRFToken", csrfToken);
                }
                opts.headers = headers;
            }
            return originalFetch(input, opts);
        };
    }

    document.addEventListener("DOMContentLoaded", function () {
        // 2. Enforce minimum date as today ONLY on date inputs explicitly marked data-min-today="true"
        const today = new Date();
        const localDate = new Date(
            today.getTime() - today.getTimezoneOffset() * 60000
        ).toISOString().split("T")[0];

        document.querySelectorAll('input[type="date"][data-min-today="true"]').forEach(input => {
            if (!input.min) {
                input.min = localDate;
            }
        });

        // 3. Auto-dismiss flash alerts after 6 seconds
        document.querySelectorAll(".alert-dismissible.auto-dismiss").forEach(alert => {
            setTimeout(() => {
                const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
                if (bsAlert) bsAlert.close();
            }, 6000);
        });

        // 4. Confirmation prompts
        document.querySelectorAll("[data-confirm]").forEach(el => {
            el.addEventListener("click", function (e) {
                const message = this.getAttribute("data-confirm") || "Are you sure you want to proceed?";
                if (!confirm(message)) {
                    e.preventDefault();
                }
            });
        });

        // 5. Mobile sidebar toggle in Patient Portal
        const sidebar = document.getElementById("portalSidebar");
        const backdrop = document.getElementById("portalBackdrop");
        const toggleBtn = document.getElementById("sidebarToggleBtn");
        const closeBtn = document.getElementById("sidebarCloseBtn");

        function toggleSidebar(forceOpen) {
            if (!sidebar || !backdrop) return;
            const shouldOpen = typeof forceOpen === "boolean" ? forceOpen : !sidebar.classList.contains("open");
            sidebar.classList.toggle("open", shouldOpen);
            backdrop.classList.toggle("open", shouldOpen);
        }

        if (toggleBtn) toggleBtn.addEventListener("click", () => toggleSidebar(true));
        if (closeBtn) closeBtn.addEventListener("click", () => toggleSidebar(false));
        if (backdrop) backdrop.addEventListener("click", () => toggleSidebar(false));

        // 6. AI Hospital Assistant Drawer
        const aiFab = document.getElementById("aiAssistantToggle");
        const aiPanel = document.getElementById("aiAssistantPanel");
        const aiClose = document.getElementById("aiAssistantClose");
        const aiForm = document.getElementById("aiAssistantForm");
        const aiInput = document.getElementById("aiAssistantInput");
        const aiMessages = document.getElementById("aiAssistantMessages");

        if (aiFab && aiPanel) {
            aiFab.addEventListener("click", () => {
                aiPanel.classList.toggle("open");
                if (aiPanel.classList.contains("open") && aiInput) {
                    aiInput.focus();
                }
            });
        }
        if (aiClose && aiPanel) {
            aiClose.addEventListener("click", () => aiPanel.classList.remove("open"));
        }

        function appendChatMessage(text, isUser, links) {
            if (!aiMessages) return;
            const bubble = document.createElement("div");
            bubble.className = "ai-msg " + (isUser ? "ai-msg-user" : "ai-msg-bot");
            bubble.textContent = text;
            if (Array.isArray(links) && links.length > 0) {
                const linksWrap = document.createElement("div");
                linksWrap.className = "mt-2 d-flex flex-wrap gap-1";
                links.forEach(item => {
                    const a = document.createElement("a");
                    a.href = item.url;
                    a.className = "btn btn-sm btn-outline-cp-navy rounded-pill py-0 px-2 x-small";
                    a.textContent = item.label;
                    linksWrap.appendChild(a);
                });
                bubble.appendChild(linksWrap);
            }
            aiMessages.appendChild(bubble);
            aiMessages.scrollTop = aiMessages.scrollHeight;
        }

        function sendAssistantQuery(queryText) {
            if (!queryText) return;
            appendChatMessage(queryText, true);
            fetch("/api/assistant", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ message: queryText })
            })
                .then(res => res.json())
                .then(data => {
                    appendChatMessage(data.reply || "Sorry, I could not process that request.", false, data.links || []);
                })
                .catch(() => {
                    appendChatMessage("Unable to connect right now. Please try again shortly.", false);
                });
        }

        if (aiForm && aiInput) {
            aiForm.addEventListener("submit", function (e) {
                e.preventDefault();
                const text = aiInput.value.trim();
                if (!text) return;
                aiInput.value = "";
                sendAssistantQuery(text);
            });
        }

        document.querySelectorAll("[data-ai-prompt]").forEach(btn => {
            btn.addEventListener("click", function () {
                const prompt = this.getAttribute("data-ai-prompt");
                if (aiPanel && !aiPanel.classList.contains("open")) {
                    aiPanel.classList.add("open");
                }
                sendAssistantQuery(prompt);
            });
        });

        // 7. Render QR codes cleanly via qrcode-generator (with fallback code badge)
        document.querySelectorAll("[data-qr-value]").forEach(container => {
            const val = container.getAttribute("data-qr-value");
            if (!val) return;
            if (typeof window.qrcode === "function") {
                try {
                    const qr = window.qrcode(0, "M");
                    qr.addData(val);
                    qr.make();
                    container.innerHTML = qr.createSvgTag({ cellSize: 4, margin: 2 });
                    const svg = container.querySelector("svg");
                    if (svg) {
                        svg.style.width = container.getAttribute("data-qr-size") || "140px";
                        svg.style.height = container.getAttribute("data-qr-size") || "140px";
                    }
                    return;
                } catch (err) {
                    // Fall through to deterministic pass badge
                }
            }
            container.innerHTML = `<div class="p-3 text-center border rounded-3 bg-light"><i class="bi bi-qr-code fs-1 text-cp-navy d-block"></i><span class="small fw-bold">${val}</span></div>`;
        });
    });
})();
