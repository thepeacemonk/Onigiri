// Onigiri Performance Engine
function ONIGIRI_T(key, fallback) {
    if (window.OnigiriI18n && typeof OnigiriI18n.t === 'function') {
        return OnigiriI18n.t(key, fallback);
    }
    return fallback;
}

const ONIGIRI_EMOJI_SPRITE_ASSETS = {
    "🤍": "heart_white.svg",
    "🧼": "soap.svg",
    "💀": "skull.svg",
    "📄": "paper.svg",
    "📝": "memo.svg",
    "📖": "open_book.svg",
    "🍙": "onigiri.svg",
    "🩷": "heart_light_pink.svg",
    "💕": "two_hearts.svg",
    "🌸": "cherry_blossom.svg",
    "🌷": "tulip.svg",
    "🪷": "lotus.svg",
    "🧠": "brain.svg",
    "🦑": "squid.svg",
    "❤️": "heart_red.svg",
    "🫀": "anatomical_heart.svg",
    "📕": "red_book.svg",
    "🔥": "fire.svg",
    "🍉": "watermelon.svg",
    "🧡": "heart_orange.svg",
    "🍊": "tangerine.svg",
    "🍹": "tropical_drink.svg",
    "🧇": "waffle.svg",
    "🍍": "pineapple.svg",
    "⭐": "star.svg",
    "✨": "sparkle.svg",
    "⚡": "bolt.svg",
    "🏆": "trophy.svg",
    "💛": "heart_yellow.svg",
    "📙": "yellow_book.svg",
    "✏️": "pen.svg",
    "🍋‍🟩": "lime.svg",
    "💚": "heart_green.svg",
    "📗": "green_book.svg",
    "🌱": "emoji.svg",
    "🍀": "four_leaf_clover.svg",
    "🍃": "leaf_fluttering_in_wind.svg",
    "🌳": "deciduous_tree.svg",
    "🌲": "evergreen_tree.svg",
    "🎄": "christmas_tree.svg",
    "🍵": "teacup_without_handle.svg",
    "💙": "blue_heart.svg",
    "📘": "blue_book.svg",
    "💧": "droplet.svg",
    "💎": "gem_stone.svg",
    "🧪": "test_tube.svg",
    "🍇": "grapes.svg",
    "🔬": "microscope.svg",
    "💻": "computer.svg",
    "📟": "pager.svg",
    "🎮": "videogame.svg",
    "🍡": "dango.svg",
    "📚": "books.svg",
    "🗺️": "world_map.svg",
};

function onigiriEmojiSpriteUrl(iconVal) {
    if (!iconVal || !iconVal.startsWith('emoji:')) return '';
    const emoji = iconVal.replace('emoji:', '');
    const normalizedEmoji = emoji.replace(/[\ufe0e\ufe0f]/g, '');
    let asset = ONIGIRI_EMOJI_SPRITE_ASSETS[emoji] || ONIGIRI_EMOJI_SPRITE_ASSETS[normalizedEmoji];
    if (!asset) {
        for (const [key, value] of Object.entries(ONIGIRI_EMOJI_SPRITE_ASSETS)) {
            if (key.replace(/[\ufe0e\ufe0f]/g, '') === normalizedEmoji) {
                asset = value;
                break;
            }
        }
    }
    if (!asset) return '';
    const pkg = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.addonPackage) || '1011095603';
    return `/_addons/${pkg}/system_files/emojis/${asset}`;
}

window.OnigiriEngine = {
    currentHoveredRow: null,
    controllerFocusedRow: null,
    _deckNavigationPending: false,
    _dnd: null,
    _searchDebounceTimer: null,
    _multiSelectedDecks: new Set(),
    _lastSelectedDid: null,
    _profileResizeTimer: null,
    _responsiveGridCleanups: new Map(),
    _responsivePageCleanup: null,

    init: function () {
        this.initResponsiveWidgets();
        this.deckListContainer = document.getElementById('deck-list-container');
        if (!this.deckListContainer) {
            return;
        }

        this.bindEvents();
        this.bindDeckSearchControls();
        this.bindGlobalSelectionKeys();
        this.initSidebarProfileMetrics();

        // Initial processing of already loaded nodes
        this.processNewNodes([document.body]);
        this.observeMutations();
        this.restoreScrollPosition();
    },

    initResponsiveWidgets: function () {
        const cleanups = this._responsiveGridCleanups;
        // Same-document redraws replace grids without unloading the page.
        // Disconnect observers and remove fallback listeners for those nodes.
        cleanups.forEach((cleanup, grid) => {
            if (!grid.isConnected) cleanup();
        });
        if (!this._responsivePageCleanup) {
            this._responsivePageCleanup = () => {
                cleanups.forEach(cleanup => cleanup());
                window.removeEventListener('pagehide', this._responsivePageCleanup);
                this._responsivePageCleanup = null;
            };
            window.addEventListener('pagehide', this._responsivePageCleanup, { once: true });
        }
        document.querySelectorAll('.unified-grid[data-grid-columns]').forEach(grid => {
            if (cleanups.has(grid)) return;
            let observer = null, frame = 0, disposed = false;
            const reflow = () => {
                if (disposed || frame) return;
                frame = window.requestAnimationFrame(() => {
                    frame = 0;
                    if (!disposed && grid.isConnected) this.reflowWidgetGrid(grid);
                });
            };
            this.reflowWidgetGrid(grid);
            if (window.ResizeObserver) {
                observer = new ResizeObserver(reflow);
                grid._onigiriResizeObserver = observer;
                observer.observe(grid);
            } else {
                window.addEventListener('resize', reflow, { passive: true });
            }
            cleanups.set(grid, () => {
                disposed = true;
                if (frame) window.cancelAnimationFrame(frame);
                if (observer) observer.disconnect();
                window.removeEventListener('resize', reflow);
                delete grid._onigiriResizeObserver;
                delete grid._onigiriSavedTiles;
                cleanups.delete(grid);
            });
        });
    },

    reflowWidgetGrid: function (grid) {
        const savedColumns = Number(grid.dataset.gridColumns) || 1;
        // Permit a little compression, then reflow instead of reducing a card
        // to a sliver. Measure the panel, so sidebar resizing works as well.
        const minColumn = Math.max(200, (Number(grid.dataset.gridColumnWidth) || 250) * 0.8);
        const columns = Math.max(1, Math.min(savedColumns,
            Math.floor((grid.clientWidth + 15) / (minColumn + 15))));
        if (!grid.clientWidth || grid.dataset.activeColumns === String(columns)) return;
        grid.dataset.activeColumns = String(columns);
        if (!grid._onigiriSavedTiles) {
            grid._onigiriSavedTiles = Array.from(grid.children)
                .filter(element => element.style.gridArea)
                .map(element => {
                    const area = element.style.gridArea;
                    const parts = area.match(/\d+/g) || [];
                    return {
                        element, area,
                        row: Number(parts[0]) || 1, col: Number(parts[1]) || 1,
                        rows: Number(parts[2]) || 1, cols: Number(parts[3]) || 1,
                        title: !!element.querySelector?.('.onigiri-widget-title'),
                    };
                }).sort((a, b) => a.row - b.row || a.col - b.col);
        }
        if (columns === savedColumns) {
            grid.style.gridTemplateColumns = '';
            grid.style.gridTemplateRows = '';
            grid._onigiriSavedTiles.forEach(tile => { tile.element.style.gridArea = tile.area; });
            return;
        }
        grid.style.gridTemplateColumns = `repeat(${columns}, minmax(0, 1fr))`;
        const occupied = new Set();
        const titleRows = new Set();
        let cursor = 0;
        grid._onigiriSavedTiles.forEach(tile => {
            const span = Math.min(columns, tile.cols);
            let row, col;
            // Scan forward in reading order. Never backfill holes ahead of an
            // earlier widget; wide/tall cards keep their relative order.
            for (;; cursor++) {
                row = Math.floor(cursor / columns);
                col = cursor % columns;
                if (col + span > columns) continue;
                let free = true;
                for (let r = row; r < row + tile.rows && free; r++) {
                    for (let c = col; c < col + span; c++) {
                        if (occupied.has(`${r}:${c}`)) { free = false; break; }
                    }
                }
                if (free) break;
            }
            for (let r = row; r < row + tile.rows; r++) {
                for (let c = col; c < col + span; c++) occupied.add(`${r}:${c}`);
            }
            tile.element.style.gridArea = `${row + 1} / ${col + 1} / span ${tile.rows} / span ${span}`;
            if (tile.title && span === columns && tile.rows === 1) titleRows.add(row);
            cursor++;
        });
        const rowHeight = Number(grid.dataset.gridRowHeight) || 150;
        const lastTitle = titleRows.size ? Math.max(...titleRows) : -1;
        grid.style.gridTemplateRows = lastTitle < 0 ? 'none' :
            Array.from({ length: lastTitle + 1 }, (_, row) => titleRows.has(row) ? 'min-content' : `${rowHeight}px`).join(' ');
    },

    openDeck: function (event, deckId) {
        if (event) {
            event.preventDefault();
            event.stopPropagation();
            if (typeof event.stopImmediatePropagation === 'function') {
                event.stopImmediatePropagation();
            }
        }

        // A double-click, controller button bounce, or overlapping click
        // handlers must never start two DeckBrowser -> Overview transitions.
        // The page is replaced after a successful command, so this lock does
        // not need a timer that could fire against a destroyed webview.
        if (this._deckNavigationPending) return false;
        this._deckNavigationPending = true;
        document.documentElement.classList.add('onigiri-deck-navigation-pending');
        if (typeof window.__onigiriReleasePageGraphics === 'function') {
            window.__onigiriReleasePageGraphics();
        }
        // Give Chromium one task boundary to release GPU resources before the
        // shared main webview is replaced by the Overview page.
        setTimeout(() => pycmd(`open:${deckId}`), 0);
        return false;
    },

    systemIconUrl: function (filename) {
        const pkg = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.addonPackage) || '';
        if (!pkg || !filename) return '';
        const aliases = {
            'add_subdeck.svg': 'add-subdeck.svg',
            'create_deck.svg': 'add-deck.svg',
            'filtered_deck.svg': 'filtered-deck.svg',
        };
        return `/_addons/${pkg}/system_files/system_icons/unavailable_for_users/${aliases[filename] || filename}`;
    },

    createMaskIcon: function (iconUrl, options = {}) {
        const icon = document.createElement('span');
        icon.className = options.className || '';
        const size = options.size || 16;
        icon.style.cssText = [
            'display:inline-block',
            `width:${size}px`,
            `height:${size}px`,
            'flex:0 0 auto',
            `background:${options.color || 'currentColor'}`,
            `mask:url("${iconUrl}") center / contain no-repeat`,
            `-webkit-mask:url("${iconUrl}") center / contain no-repeat`,
        ].join(';');
        return icon;
    },

    preloadMaskIcons: function (urls) {
        (urls || []).forEach((url) => {
            if (!url) return;
            const img = new Image();
            img.decoding = 'async';
            img.src = url;
        });
    },

    escapeSelectorValue: function (value) {
        if (window.CSS && typeof CSS.escape === 'function') return CSS.escape(String(value));
        return String(value).replace(/["\\]/g, '\\$&');
    },

    _beginOverrideState: function (className) {
        if (className) document.body.classList.add(className);
    },

    _endOverrideState: function (className) {
        if (className) document.body.classList.remove(className);
    },

    _clearAllRowVisualStates: function () {
        document.querySelectorAll('tr.deck').forEach(row => {
            row.classList.remove(
                'is-hovered',
                'ctx-row-active',
                'drag-over-target',
                'drop-before',
                'drop-after',
                'is-dragging',
                'dragging',
                'drag-over-before',
                'drag-over-after',
                'drag-over-nest'
            );
        });
        this.currentHoveredRow = null;
    },

    clearDialogFocus: function () {
        this._clearAllRowVisualStates();
        document.body.classList.remove('dialog-focus');
    },

    setCardEditingDim: function (dimmed) {
        if (dimmed) {
            document.body.classList.add('is-card-editing');
            const container = document.querySelector('.container.modern-main-menu');
            if (container) container.classList.add('is-card-editing');
        } else {
            document.body.classList.remove('is-card-editing');
            const container = document.querySelector('.container.modern-main-menu');
            if (container) container.classList.remove('is-card-editing');
        }
    },

    closestElement: function (target, selector) {
        return target && target.closest ? target.closest(selector) : null;
    },

    /**
     * Replaces the deck tree's HTML content without a full page reload,
     * preserving scroll position.
     * @param {string} newHtml The new HTML for the deck tree's <tbody>.
     */
    updateDeckTree: function (newHtml) {
        if (!this.deckListContainer) return;

        const tableBody = this.deckListContainer.querySelector('table.deck-table tbody');
        if (!tableBody) return;

        this._dndEnd(false);
        this._lastMouseTarget = null;
        this.deckListContainer.classList.add('scroll-restoring');

        const previousIds = new Set();
        tableBody.querySelectorAll('tr.deck[data-did]').forEach(row => previousIds.add(row.dataset.did));
        // Release strong references to rows about to be detached by innerHTML.
        this.currentHoveredRow = null;
        this.controllerFocusedRow = null;
        tableBody.innerHTML = newHtml;

        tableBody.querySelectorAll('tr.deck[data-did]').forEach((row) => {
            if (!previousIds.has(row.dataset.did)) {
                row.classList.add('deck-row-appear');
            }
        });

        // Process this subtree once. children is a live HTMLCollection without forEach.
        this.processNewNodes([tableBody]);
        this.restoreScrollPosition();

        if (typeof window.updateDeckLayouts === 'function') {
            window.updateDeckLayouts();
        }
        // Drain mutations caused by our own innerHTML replacement so
        // observeMutations() does not re-run processNewNodes + updateDeckLayouts.
        if (this._deckObserver) {
            this._deckObserver.takeRecords();
        }

        clearTimeout(this._scrollRestoreTimer);
        this._scrollRestoreTimer = setTimeout(() => {
            this.deckListContainer.classList.remove('scroll-restoring');
        }, 50);
    },

    getSidebarProfileBar: function () {
        return document.querySelector('.sidebar-expanded-content > .profile-bar, .sidebar-expanded-content .profile-bar, .sidebar-expanded-content > .onigiri-profile, .sidebar-expanded-content .onigiri-profile');
    },

    updateSidebarProfileMetrics: function () {
        const profileBar = this.getSidebarProfileBar();
        if (!profileBar) return;

        const header = document.getElementById('deck-list-header');
        const fallbackWidth = profileBar.parentElement ? profileBar.parentElement.clientWidth : profileBar.offsetWidth;
        const headerWidth = header ? Math.floor(header.getBoundingClientRect().width) : fallbackWidth;
        const width = Math.max(0, headerWidth || fallbackWidth || 0);
        profileBar.style.setProperty('--onigiri-deck-header-width', `${width}px`);
        if (width) profileBar.style.width = `${width}px`;
    },

    initSidebarProfileMetrics: function () {
        this.updateSidebarProfileMetrics();
        const onResize = () => {
            window.clearTimeout(this._profileResizeTimer);
            this._profileResizeTimer = window.setTimeout(() => this.updateSidebarProfileMetrics(), 80);
        };
        window.addEventListener('resize', onResize, { passive: true });

        let observer = null;
        if (typeof ResizeObserver !== 'undefined') {
            observer = new ResizeObserver(() => {
                window.clearTimeout(this._profileResizeTimer);
                this._profileResizeTimer = window.setTimeout(() => this.updateSidebarProfileMetrics(), 16);
            });
            
            window.setTimeout(() => {
                const sidebar = document.querySelector('.sidebar-left');
                if (sidebar && observer) observer.observe(sidebar);
                
                const header = document.getElementById('deck-list-header');
                if (header && observer) observer.observe(header);
            }, 0);
        }

        window.addEventListener('pagehide', () => {
            window.clearTimeout(this._profileResizeTimer);
            window.removeEventListener('resize', onResize);
            if (observer) { observer.disconnect(); observer = null; }
        }, { once: true });

        window.setTimeout(() => this.updateSidebarProfileMetrics(), 120);
    },

    /** Saves the current scroll position to session storage. */
    saveScrollPosition: function () {
        if (this.deckListContainer) {
            sessionStorage.setItem('deckListScrollTop', this.deckListContainer.scrollTop);
        }
    },

    bindDeckSearchControls: function () {
        const searchInput = document.getElementById('onigiri-deck-search-input');
        if (searchInput && !searchInput.dataset.searchBound) {
            searchInput.dataset.searchBound = 'true';
            searchInput.addEventListener('input', (event) => this._filterDecks(event.target.value));
            searchInput.addEventListener('keydown', (event) => {
                if (event.key === 'Escape') {
                    this._closeDeckSearch();
                }
            });
        }

        const searchClose = document.getElementById('onigiri-deck-search-close');
        if (searchClose && !searchClose.dataset.searchBound) {
            searchClose.dataset.searchBound = 'true';
            searchClose.addEventListener('click', () => this._closeDeckSearch());
        }
    },

    toggleDeckSearch: function () {
        const bar = document.getElementById('onigiri-deck-search-bar');
        const input = document.getElementById('onigiri-deck-search-input');
        if (!bar || !input) return;

        if (bar.classList.contains('is-visible')) {
            this._closeDeckSearch();
            return;
        }

        bar.classList.remove('is-closing');
        bar.classList.add('is-visible');
        input.value = '';
        requestAnimationFrame(() => {
            try {
                input.focus({ preventScroll: true });
            } catch (error) {
                input.focus();
            }
        });
    },

    _closeDeckSearch: function () {
        const bar = document.getElementById('onigiri-deck-search-bar');
        const input = document.getElementById('onigiri-deck-search-input');
        if (!bar || !input) return;

        window.clearTimeout(this._searchDebounceTimer);
        this._searchDebounceTimer = null;
        input.value = '';
        this.saveScrollPosition();
        this._filterDecks('');
        bar.classList.add('is-closing');
        window.setTimeout(() => {
            bar.classList.remove('is-visible', 'is-closing');
        }, 110);
    },

    _filterDecks: function (query) {
        const nextQuery = (query || '').trim();
        window.clearTimeout(this._searchDebounceTimer);
        this._searchDebounceTimer = window.setTimeout(() => {
            const mode = window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.sidebarContentMode;
            const command = mode === 'tags'
                ? 'onigiri_tag_search:'
                : 'onigiri_deck_search:';
            pycmd(command + nextQuery);
        }, 150);
    },

    /** Restores the scroll position from session storage. */
    restoreScrollPosition: function () {
        const savedScroll = sessionStorage.getItem('deckListScrollTop');
        if (savedScroll !== null && this.deckListContainer) {
            this.deckListContainer.scrollTop = parseInt(savedScroll, 10);
        }
    },

    bindGlobalSelectionKeys: function () {
        if (document.body.dataset.onigiriMultiSelectKeysBound) return;
        document.body.dataset.onigiriMultiSelectKeysBound = 'true';
        const onKeydown = (event) => {
            const target = event.target;
            if (target?.closest?.('dialog.onigiri-merge-backdrop[open]')) return;
            const isTyping = target && (
                target.tagName === 'INPUT' ||
                target.tagName === 'TEXTAREA' ||
                target.isContentEditable
            );
            if (isTyping) return;
            if (event.key === 'Escape' && this._multiSelectedDecks.size > 0) {
                event.preventDefault();
                this.clearMultiSelection();
            }
            if ((event.ctrlKey || event.metaKey) && String(event.key).toLowerCase() === 'a') {
                if (this.selectAllDecks()) event.preventDefault();
            }
        };
        document.addEventListener('keydown', onKeydown, true);
        window.addEventListener('pagehide', () => {
            document.removeEventListener('keydown', onKeydown, true);
            if (this._quickMenuDismissTimer) {
                clearTimeout(this._quickMenuDismissTimer);
                this._quickMenuDismissTimer = null;
            }
            if (typeof this._quickMenuDismissCleanup === 'function') {
                this._quickMenuDismissCleanup();
                this._quickMenuDismissCleanup = null;
            }
        }, { once: true });
    },

    visibleDeckRows: function () {
        if (!this.deckListContainer) return [];
        return Array.from(this.deckListContainer.querySelectorAll('tr.deck[data-did]'));
    },

    /** Controller navigation for the deck browser. */
    moveDeck: function (delta) {
        const rows = this.visibleDeckRows();
        if (!rows.length) return false;

        let index = this.controllerFocusedRow ? rows.indexOf(this.controllerFocusedRow) : -1;
        index = Math.max(0, Math.min(rows.length - 1, index + Number(delta || 0)));
        const row = rows[index];

        if (this.controllerFocusedRow) {
            this.controllerFocusedRow.classList.remove('onigiri-controller-focused');
        }
        if (!document.getElementById('onigiri-controller-focus-style')) {
            const style = document.createElement('style');
            style.id = 'onigiri-controller-focus-style';
            style.textContent = '.onigiri-controller-focused { outline: 2px solid #86E76E !important; outline-offset: -2px !important; }';
            document.head.appendChild(style);
        }
        this.controllerFocusedRow = row;
        row.classList.add('onigiri-controller-focused');
        row.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
        return true;
    },

    selectDeck: function () {
        const rows = this.visibleDeckRows();
        const row = this.controllerFocusedRow && rows.includes(this.controllerFocusedRow)
            ? this.controllerFocusedRow
            : rows[0];
        const link = row && row.querySelector('a.deck');
        if (!link) return false;
        // The normal anchor click is intercepted by Onigiri's delayed
        // single/double-click handler.  Controller selection is explicit,
        // so invoke Anki's deck command directly and open on the first press.
        if (typeof pycmd === 'function' && row.dataset.did) {
            pycmd(`open:${row.dataset.did}`);
        } else {
            link.click();
        }
        return true;
    },

    toggleProfile: function () {
        if (window.OnigiriProfileSidebar && typeof window.OnigiriProfileSidebar.toggle === 'function') {
            window.OnigiriProfileSidebar.toggle();
            return true;
        }
        const profileBar = document.querySelector(
            '.sidebar-expanded-content > .profile-bar, '
            + '.sidebar-expanded-content .profile-bar, '
            + '.sidebar-expanded-content > .onigiri-profile, '
            + '.sidebar-expanded-content .onigiri-profile'
        );
        if (profileBar) {
            profileBar.click();
            return true;
        }
        return false;
    },

    closeProfile: function () {
        if (window.OnigiriProfileSidebar && typeof window.OnigiriProfileSidebar.close === 'function') {
            window.OnigiriProfileSidebar.close();
            return true;
        }
        return false;
    },

    selectAllDecks: function () {
        const rows = this.visibleDeckRows();
        if (!rows.length) return false;
        this._multiSelectedDecks.clear();
        rows.forEach(row => this._multiSelectedDecks.add(row.dataset.did));
        this._lastSelectedDid = rows[rows.length - 1].dataset.did;
        this.updateMultiSelectionVisuals();
        return true;
    },

    clearMultiSelection: function () {
        this._multiSelectedDecks.clear();
        this._lastSelectedDid = null;
        this.updateMultiSelectionVisuals();
    },

    toggleMultiSelection: function (row, event) {
        if (!row || !row.dataset.did) return;
        const did = row.dataset.did;

        if (this._multiSelectedDecks.has(did)) {
            this._multiSelectedDecks.delete(did);
        } else {
            this._multiSelectedDecks.add(did);
        }

        this._lastSelectedDid = this._multiSelectedDecks.has(did) ? did : null;
        this.updateMultiSelectionVisuals();
    },

    updateMultiSelectionVisuals: function () {
        const selected = this._multiSelectedDecks;
        document.querySelectorAll('tr.deck[data-did]').forEach(row => {
            row.classList.toggle('is-multi-selected', selected.has(row.dataset.did));
        });
        document.body.classList.toggle('has-multi-select', selected.size > 0);
        this.updateMultiSelectBadge();
    },

    updateMultiSelectBadge: function () {
        let badge = document.getElementById('onigiri-multiselect-badge');
        if (this._multiSelectedDecks.size === 0) {
            if (badge) badge.remove();
            return;
        }
        if (!badge) {
            badge = document.createElement('span');
            badge.id = 'onigiri-multiselect-badge';
            badge.setAttribute('role', 'button');
            badge.tabIndex = 0;
            badge.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                this.clearMultiSelection();
            });
            badge.addEventListener('keydown', (event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    event.stopPropagation();
                    this.clearMultiSelection();
                }
            });
        }
        const actions = document.querySelector('#deck-list-header .deck-header-actions');
        const searchBtn = document.getElementById('onigiri-search-toolbar-btn');
        if (actions && badge.parentElement !== actions) {
            actions.insertBefore(badge, searchBtn && searchBtn.parentElement === actions ? searchBtn : actions.firstChild);
        } else if (!actions && badge.parentElement !== document.body) {
            document.body.appendChild(badge);
        }
        badge.textContent = `${this._multiSelectedDecks.size} selected`;
    },

    getOrganizingDeckRow: function (event) {
        if (!event || !(event.ctrlKey || event.metaKey || event.shiftKey)) return null;
        if (event.button !== undefined && event.button !== 0) return null;
        const target = event.target;
        if (!target || !target.closest) return null;
        if (target.closest('a.collapse, .opts, .drag-handle, button, input, textarea')) return null;

        const deckRow = target.closest('tr.deck[data-did]');
        if (!deckRow || !this.deckListContainer || !this.deckListContainer.contains(deckRow)) {
            return null;
        }
        return deckRow;
    },

    handleOrganizingDeckMouseDown: function (event) {
        const deckRow = this.getOrganizingDeckRow(event);
        if (!deckRow) return false;
        event.preventDefault();
        return true;
    },

    handleOrganizingDeckClick: function (event) {
        const deckRow = this.getOrganizingDeckRow(event);
        if (!deckRow) return false;

        event.preventDefault();
        event.stopPropagation();
        if (typeof event.stopImmediatePropagation === 'function') {
            event.stopImmediatePropagation();
        }
        const selection = window.getSelection ? window.getSelection() : null;
        if (selection && typeof selection.removeAllRanges === 'function') {
            selection.removeAllRanges();
        }
        this.toggleMultiSelection(deckRow, event);
        return true;
    },

    /** Binds event listeners to handle interactions. */
    bindEvents: function () {
        if (this.deckListContainer.dataset.engineBound) return;
        this.deckListContainer.dataset.engineBound = 'true';
        this.applyFilterButtonStates();

        this.deckListContainer.addEventListener('animationend', (event) => {
            if (event.animationName === 'deckRowAppear') event.target.classList.remove('deck-row-appear');
        });

        // Prevent native browser range text selection on Shift/Ctrl/Cmd+Click.
        this.deckListContainer.addEventListener('mousedown', (event) => {
            this.handleOrganizingDeckMouseDown(event);
        }, true);

        // Modifier-key deck selection must run in capture phase so inline deck
        // link handlers never open a deck while the user is organizing rows.
        this.deckListContainer.addEventListener('click', (event) => {
            this.handleOrganizingDeckClick(event);
        }, true);

        // --- Listener: Keep row hovered while mouse is over it ---
        this.deckListContainer.addEventListener('mouseenter', (event) => {
            const deckRow = event.target.closest('tr.deck');
            if (deckRow) {
                if (this.currentHoveredRow && this.currentHoveredRow !== deckRow) {
                    this.currentHoveredRow.classList.remove('is-hovered');
                }
                this.currentHoveredRow = deckRow;
                deckRow.classList.add('is-hovered');
            }
        }, true);

        this.deckListContainer.addEventListener('mouseleave', (event) => {
            const deckRow = event.target.closest('tr.deck');
            if (deckRow && deckRow === this.currentHoveredRow) {
                deckRow.classList.remove('is-hovered');
                this.currentHoveredRow = null;
            }
        }, true);

        this.deckListContainer.addEventListener('mousemove', (event) => {
            if (event.target === this._lastMouseTarget) return;
            this._lastMouseTarget = event.target;
            const deckRow = event.target.closest('tr.deck');
            if (deckRow === this.currentHoveredRow) return;
            if (this.currentHoveredRow) {
                this.currentHoveredRow.classList.remove('is-hovered');
            }
            this.currentHoveredRow = deckRow || null;
            if (deckRow) deckRow.classList.add('is-hovered');
        }, { passive: true });

        this.deckListContainer.addEventListener('mouseleave', () => {
            this._lastMouseTarget = null;
            if (this.currentHoveredRow) {
                this.currentHoveredRow.classList.remove('is-hovered');
                this.currentHoveredRow = null;
            }
        });

        // --- Unified Click Handler for Deck List ---
        // This single listener handles both deck collapse and double-click-to-study.
        let clickTimer = null;
        this.deckListContainer.addEventListener('click', (event) => {
            const target = event.target;

            // Case 1: Click was on a collapse icon.
            // We save the scroll position and then simply let the event proceed.
            // The `onclick` attribute on the <a> tag will handle the pycmd call.
            // We must NOT call event.preventDefault() or return, as that would
            // block the pycmd from firing.
            const collapseLink = target.closest('a.collapse');
            if (collapseLink) {
                this.saveScrollPosition();
                // Allow the default action (onclick attribute) to happen.
                return;
            }

            // Case 2: Click was on the options/gear icon. Ignore it.
            if (target.closest('.opts')) {
                return;
            }

            if (target.closest('.drag-handle')) {
                event.stopPropagation();
                return;
            }

            // Case 4: Click was on the deck row itself. Handle double-click to study.
            // This part of the listener will only be reached if the click was NOT on a collapse icon
            // AND not on the favorite star.
            const deckRow = target.closest('tr.deck');
            if (!deckRow) return;

            if (event.ctrlKey || event.metaKey || event.shiftKey) {
                event.preventDefault();
                event.stopPropagation();
                this.toggleMultiSelection(deckRow, event);
                return;
            }

            if (this._multiSelectedDecks.size > 0) {
                this.clearMultiSelection();
            }

            // Prevent the default link navigation, as we are managing it with a timer.
            event.preventDefault();

            if (!clickTimer) {
                // First click, start timer.
                clickTimer = setTimeout(() => { clickTimer = null; }, 300);
            } else {
                // Second click, fire study action and clear timer.
                clearTimeout(clickTimer);
                clickTimer = null;
                const mainLink = deckRow.querySelector('a.deck');
                if (mainLink) mainLink.click();
            }
        });

        const onDocClickClearMulti = (event) => {
            if (this._multiSelectedDecks.size === 0) return;
            if (event.target.closest('#deck-list-container, .onigiri-quick-menu, #onigiri-multiselect-badge, .onigiri-merge-backdrop')) return;
            this.clearMultiSelection();
        };
        document.addEventListener('click', onDocClickClearMulti);
        window.addEventListener('pagehide', () => {
            document.removeEventListener('click', onDocClickClearMulti);
        }, { once: true });

        // --- Quick deck context menu ---
        this.deckListContainer.addEventListener('contextmenu', (event) => {
            const deckRow = event.target.closest('tr.deck[data-did]');
            if (!deckRow) return;
            event.preventDefault();
            event.stopPropagation();
            if (this._multiSelectedDecks.size > 1 && this._multiSelectedDecks.has(deckRow.dataset.did)) {
                this.showBulkDeckContextMenu(event.clientX, event.clientY);
                return;
            }
            this.showDeckContextMenu(event.clientX, event.clientY, deckRow.dataset.did);
        });

        if (!document.body.dataset.onigiriFilterStateBound) {
            document.body.dataset.onigiriFilterStateBound = 'true';
            const onDocFilterClick = (event) => {
                const clickable = event.target.closest('[onclick]');
                if (!clickable) return;
                const onclick = clickable.getAttribute('onclick') || '';
                if (onclick.includes('onigiri_filter_favourites') || onclick.includes('onigiri_filter_favorites')) {
                    window.ONIGIRI_CONFIG = window.ONIGIRI_CONFIG || {};
                    window.ONIGIRI_CONFIG.filters = window.ONIGIRI_CONFIG.filters || {};
                    window.ONIGIRI_CONFIG.filters.favorites = !window.ONIGIRI_CONFIG.filters.favorites;
                    this.applyFilterButtonStates();
                } else if (onclick.includes('onigiri_filter_marked')) {
                    window.ONIGIRI_CONFIG = window.ONIGIRI_CONFIG || {};
                    window.ONIGIRI_CONFIG.filters = window.ONIGIRI_CONFIG.filters || {};
                    window.ONIGIRI_CONFIG.filters.marked = !window.ONIGIRI_CONFIG.filters.marked;
                    this.applyFilterButtonStates();
                }
            };
            document.addEventListener('click', onDocFilterClick, true);
            window.addEventListener('pagehide', () => {
                document.removeEventListener('click', onDocFilterClick, true);
            }, { once: true });
        }

        // Delegate to the stable container instead of binding each new handle.
        this.deckListContainer.addEventListener('pointerdown', (event) => {
            if (event.pointerType === 'mouse' && event.button !== 0) return;
            const handle = event.target.closest('.drag-handle');
            if (handle) this._dndStart(event, handle);
        });
        this._boundDndMove = (event) => {
            if (event.pointerId === this._dnd?.pointerId) this._dndMove(event);
        };
        this._boundDndEnd = (event) => {
            if (event.pointerId === this._dnd?.pointerId) this._dndEnd(event.type === 'pointerup');
        };
        this._cancelDrag = () => this._dndEnd(false);
    },

    applyFilterButtonStates: function () {
        const filters = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.filters) || {};
        [
            { key: 'favorites', commands: ['onigiri_filter_favourites', 'onigiri_filter_favorites'] },
            { key: 'marked', commands: ['onigiri_filter_marked'] },
        ].forEach(filter => {
            const active = !!filters[filter.key];
            filter.commands.forEach(command => {
                document.querySelectorAll(`[onclick*="${command}"]`).forEach(button => {
                    button.classList.toggle('active', active);
                    button.classList.toggle('checked', active);
                    button.setAttribute('aria-checked', active ? 'true' : 'false');
                });
            });
        });
    },

    _dndCreateGhost: function (row) {
        const rect = row.getBoundingClientRect();
        const cell = row.querySelector('td.decktd');
        const preview = document.createElement('div');
        const typeClasses = Array.from(row.classList).filter(cls => cls.indexOf('is-') === 0);
        const sidebar = document.querySelector('.sidebar-left') || document.body;
        const sidebarStyle = window.getComputedStyle(sidebar);
        const rowStyle = window.getComputedStyle(row);

        const luminanceFromRgb = (value) => {
            const match = String(value || '').match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/i);
            if (!match) return 255;
            return (0.2126 * Number(match[1])) + (0.7152 * Number(match[2])) + (0.0722 * Number(match[3]));
        };
        const sidebarBg = sidebarStyle.backgroundColor || rowStyle.backgroundColor;
        const isDarkPreview = document.body.classList.contains('night-mode')
            || document.body.classList.contains('nightMode')
            || document.documentElement.classList.contains('night-mode')
            || document.documentElement.classList.contains('nightMode')
            || luminanceFromRgb(sidebarBg) < 150;

        const dragBg = (sidebarStyle.getPropertyValue(isDarkPreview ? '--highlight-bg' : '--canvas-inset') || '').trim()
            || (isDarkPreview ? 'rgba(44, 44, 44, 0.98)' : 'rgba(255, 255, 255, 0.98)');
        const dragFg = (sidebarStyle.getPropertyValue('--fg') || rowStyle.color || '').trim()
            || (isDarkPreview ? '#e8e8e8' : '#222222');
        const dragSubtle = (sidebarStyle.getPropertyValue('--fg-subtle') || '').trim()
            || (isDarkPreview ? '#b8b8b8' : '#666666');
        const dragBorder = (sidebarStyle.getPropertyValue('--border') || '').trim()
            || (isDarkPreview ? 'rgba(255, 255, 255, 0.12)' : 'rgba(0, 0, 0, 0.1)');

        preview.className = ['onigiri-drag-preview', isDarkPreview ? 'is-dark' : 'is-light', ...typeClasses].join(' ');
        if (row.dataset.did) preview.dataset.did = row.dataset.did;
        preview.style.cssText = [
            'position:fixed',
            'z-index:9998',
            'pointer-events:none',
            `--onigiri-drag-bg:${dragBg}`,
            `--onigiri-drag-fg:${dragFg}`,
            `--onigiri-drag-subtle:${dragSubtle}`,
            `--onigiri-drag-border:${dragBorder}`,
            `width:${Math.min(Math.max(rect.width, 260), 520)}px`,
            `top:${rect.top}px`,
            `left:${rect.left}px`,
        ].join(';');
        preview.innerHTML = cell ? cell.innerHTML : row.textContent;
        preview.querySelectorAll('[onclick], a[href]').forEach((el) => {
            el.removeAttribute('onclick');
            el.removeAttribute('href');
        });
        preview.querySelectorAll('.drag-handle').forEach(handle => handle.remove());
        return preview;
    },

    _dndStart: function (event, handle) {
        const row = handle.closest('tr.deck[data-did]');
        if (!row || this._dnd) return;
        event.preventDefault();
        event.stopPropagation();
        if (handle.setPointerCapture && event.pointerId !== undefined) {
            try {
                handle.setPointerCapture(event.pointerId);
            } catch (error) {
                // QtWebEngine can reject capture during synthetic pointer sequences.
            }
        }

        const rect = row.getBoundingClientRect();
        const rows = this.visibleDeckRows();
        const sourceRows = (this._multiSelectedDecks.size > 1 && this._multiSelectedDecks.has(row.dataset.did))
            ? rows.filter(item => this._multiSelectedDecks.has(item.dataset.did))
            : [row];
        const sourceIds = sourceRows.map(item => item.dataset.did);
        const sources = new Set(sourceRows);
        const targets = rows.filter(item => !sources.has(item) && item.getClientRects().length);
        sourceRows.forEach(item => item.classList.add('is-dragging'));
        document.body.classList.add('onigiri-is-dragging');
        const ghost = this._dndCreateGhost(row);
        if (sourceIds.length > 1) {
            ghost.classList.add('is-multi-drag');
            const count = document.createElement('span');
            count.className = 'onigiri-drag-count';
            count.textContent = `${sourceIds.length} decks`;
            ghost.appendChild(count);
        }
        document.body.appendChild(ghost);

        this._dnd = {
            sourceRow: row,
            sourceRows,
            sourceIds,
            targets,
            ghostEl: ghost,
            offsetX: Math.max(18, Math.min(event.clientX - rect.left, rect.width - 18)),
            offsetY: event.clientY - rect.top,
            lastClientX: event.clientX,
            lastClientY: event.clientY,
            lastTargetRow: null,
            lastInsertType: null,
            placeholder: null,
            handle,
            pointerId: event.pointerId,
        };

        this._dndMoveRaf = 0;
        this._dndPendingPoint = null;
        this._autoScrollRaf = requestAnimationFrame(() => this._dndAutoScroll());
        window.addEventListener('pointermove', this._boundDndMove, { passive: false });
        window.addEventListener('pointerup', this._boundDndEnd);
        window.addEventListener('pointercancel', this._boundDndEnd);
        handle.addEventListener('lostpointercapture', this._boundDndEnd);
        window.addEventListener('blur', this._cancelDrag);
        window.addEventListener('pagehide', this._cancelDrag);
    },

    _dndAutoScroll: function () {
        this._autoScrollRaf = 0;
        if (!this._dnd || !this.deckListContainer) return;
        const rect = this.deckListContainer.getBoundingClientRect();
        const y = this._dnd.lastClientY;
        const previous = this.deckListContainer.scrollTop;
        const zone = 48;
        const maxSpeed = 12;
        if (y >= rect.top && y - rect.top < zone) {
            this.deckListContainer.scrollTop -= Math.ceil(maxSpeed * (1 - (y - rect.top) / zone));
        } else if (y <= rect.bottom && rect.bottom - y < zone) {
            this.deckListContainer.scrollTop += Math.ceil(maxSpeed * (1 - (rect.bottom - y) / zone));
        }
        // Stop scheduling frames at rest. A new pointer move restarts scrolling.
        if (this.deckListContainer.scrollTop !== previous) {
            this._dndApplyMove(this._dnd.lastClientX, y);
        }
    },

    _dndMove: function (event) {
        if (!this._dnd) return;
        event.preventDefault();
        this._dndPendingPoint = { x: event.clientX, y: event.clientY };
        if (this._dndMoveRaf) return;
        this._dndMoveRaf = requestAnimationFrame(() => {
            this._dndMoveRaf = 0;
            const pt = this._dndPendingPoint;
            this._dndPendingPoint = null;
            if (!this._dnd || !pt) return;
            this._dndApplyMove(pt.x, pt.y);
        });
    },

    _dndApplyMove: function (clientX, clientY) {
        const state = this._dnd;
        if (!state) return;
        state.lastClientX = clientX;
        state.lastClientY = clientY;
        if (!this._autoScrollRaf) {
            this._autoScrollRaf = requestAnimationFrame(() => this._dndAutoScroll());
        }

        // Deck rows are vertically ordered. Keep their identities for this drag,
        // but read current bounds so scrolling and variable row heights still work.
        const rows = state.targets;
        let targetRow = null;
        let targetRect = null;
        let low = 0, high = rows.length - 1;
        while (low <= high) {
            const mid = (low + high) >> 1;
            const rect = rows[mid].getBoundingClientRect();
            if (clientY < rect.top && mid > 0) high = mid - 1;
            else if (clientY > rect.bottom && mid < rows.length - 1) low = mid + 1;
            else {
                targetRow = rows[mid];
                targetRect = rect;
                break;
            }
        }

        let insertType = null;
        if (targetRow && targetRect) {
            const pct = (clientY - targetRect.top) / Math.max(1, targetRect.height);
            insertType = pct < 0.22 ? 'before' : (pct > 0.78 ? 'after' : 'nest');
        }

        // Write ghost position after reads.
        state.ghostEl.style.top = `${clientY - state.offsetY}px`;
        state.ghostEl.style.left = `${clientX - state.offsetX}px`;

        if (targetRow === state.lastTargetRow && insertType === state.lastInsertType) {
            if (state.placeholder) {
                state.placeholder.style.top = `${(insertType === 'before' ? targetRect.top : targetRect.bottom) - 2}px`;
            }
            return;
        }

        if (state.lastTargetRow) {
            state.lastTargetRow.classList.remove('drag-over-target', 'drop-before', 'drop-after');
        }
        if (state.placeholder) {
            state.placeholder.remove();
            state.placeholder = null;
        }
        state.lastTargetRow = targetRow;
        state.lastInsertType = insertType;
        if (!targetRow || !targetRect) return;

        if (insertType === 'nest') {
            targetRow.classList.add('drag-over-target');
            return;
        }

        targetRow.classList.add(insertType === 'before' ? 'drop-before' : 'drop-after');
        const top = insertType === 'before' ? targetRect.top - 2 : targetRect.bottom - 2;
        state.placeholder = this._dndMakePlaceholder(top);
    },

    _dndMakePlaceholder: function (top) {
        const rect = this.deckListContainer.getBoundingClientRect();
        const line = document.createElement('div');
        line.className = 'dnd-placeholder';
        line.style.cssText = [
            'position:fixed',
            `left:${rect.left + 12}px`,
            `width:${Math.max(20, rect.width - 24)}px`,
            `top:${top}px`,
            'height:4px',
            'border-radius:2px',
            'background:var(--accent-color,#6366f1)',
            'pointer-events:none',
            'z-index:9997',
        ].join(';');
        document.body.appendChild(line);
        return line;
    },

    _dndEnd: function (commit) {
        if (!this._dnd) return;
        const state = this._dnd;
        if (commit && this._dndPendingPoint) {
            this._dndApplyMove(this._dndPendingPoint.x, this._dndPendingPoint.y);
        }
        if (this._autoScrollRaf) {
            cancelAnimationFrame(this._autoScrollRaf);
            this._autoScrollRaf = null;
        }
        if (this._dndMoveRaf) {
            cancelAnimationFrame(this._dndMoveRaf);
            this._dndMoveRaf = 0;
        }
        this._dndPendingPoint = null;

        state.ghostEl.remove();
        document.body.classList.remove('onigiri-is-dragging');
        (state.sourceRows || [state.sourceRow]).forEach(row => row.classList.remove('is-dragging'));
        if (state.placeholder) state.placeholder.remove();
        state.lastTargetRow?.classList.remove('drag-over-target', 'drop-before', 'drop-after');
        window.removeEventListener('pointermove', this._boundDndMove);
        window.removeEventListener('pointerup', this._boundDndEnd);
        window.removeEventListener('pointercancel', this._boundDndEnd);
        state.handle.removeEventListener('lostpointercapture', this._boundDndEnd);
        window.removeEventListener('blur', this._cancelDrag);
        window.removeEventListener('pagehide', this._cancelDrag);
        if (state.handle && state.handle.releasePointerCapture && state.pointerId !== undefined) {
            try {
                state.handle.releasePointerCapture(state.pointerId);
            } catch (error) {
                // Capture may already be released by the browser.
            }
        }
        this._dnd = null;

        const targetRow = state.lastTargetRow;
        if (!commit || !targetRow?.isConnected || targetRow === state.sourceRow) return;
        if (state.sourceRows.some(row => !row.isConnected)) return;

        const sourceDids = state.sourceIds || [state.sourceRow.dataset.did];
        const sourceDid = sourceDids[0];
        const targetDid = targetRow.dataset.did;
        if (!sourceDid || !targetDid) return;

        if (state.lastInsertType === 'nest') {
            pycmd('onigiri_drag_drop:' + JSON.stringify({
                source_did: sourceDid,
                source_dids: sourceDids,
                target_did: targetDid,
                type: 'nest',
            }));
            return;
        }

        const allIds = Array.from(this.deckListContainer.querySelectorAll('tr.deck[data-did]'))
            .map(row => row.dataset.did);
        const sourceSet = new Set(sourceDids);
        const newOrder = allIds.filter(id => !sourceSet.has(id));
        const targetIndex = newOrder.indexOf(targetDid);
        if (targetIndex === -1) return;
        newOrder.splice(state.lastInsertType === 'before' ? targetIndex : targetIndex + 1, 0, ...sourceDids);
        pycmd('onigiri_drag_drop:' + JSON.stringify({
            source_did: sourceDid,
            source_dids: sourceDids,
            target_did: targetDid,
            type: state.lastInsertType,
            original_order: allIds,
            new_order: newOrder,
        }));
    },

    /** Watches for changes in the deck list and processes ONLY new elements. */
    observeMutations: function () {
        let layoutRaf = 0;
        const observer = new MutationObserver((mutations) => {
            const added = [];
            for (const mutation of mutations) {
                // Only structural changes to the row list invalidate the drag
                // targets. Changing a count or icon within a cell is harmless.
                if (this._dnd && !mutation.target.closest('tr.deck')) this._dndEnd(false);
                for (const node of mutation.addedNodes) {
                    if (node.nodeType === Node.ELEMENT_NODE && node.isConnected) added.push(node);
                }
            }
            if (this._dnd && !this._dnd.handle.isConnected) this._dndEnd(false);
            if (!this._lastMouseTarget?.isConnected) this._lastMouseTarget = null;
            if (!this.currentHoveredRow?.isConnected) this.currentHoveredRow = null;
            if (!this.controllerFocusedRow?.isConnected) this.controllerFocusedRow = null;
            // One selection refresh per batch, even when many rows were appended.
            if (added.length) this.processNewNodes(added);
            observer.takeRecords();
            if (!layoutRaf && typeof window.updateDeckLayouts === 'function') {
                layoutRaf = requestAnimationFrame(() => {
                    layoutRaf = 0;
                    window.updateDeckLayouts();
                });
            }
        });

        this._deckObserver = observer;
        observer.observe(this.deckListContainer, {
            childList: true,
            subtree: true,
        });
        window.addEventListener('pagehide', () => {
            clearTimeout(this._scrollRestoreTimer);
            clearTimeout(this._searchDebounceTimer);
            if (layoutRaf) { cancelAnimationFrame(layoutRaf); layoutRaf = 0; }
            observer.disconnect();
            if (this._deckObserver === observer) this._deckObserver = null;
        }, { once: true });
    },

    /** Processes a list of new nodes, classifying icons and adding styles. */
    processNewNodes: function (nodes) {
        let handleTemplate;
        nodes.forEach(node => {
            if (node.nodeType !== Node.ELEMENT_NODE) return;

            const elementsToProcess = [];
            if (node.matches('a.collapse, tr.deck')) {
                elementsToProcess.push(node);
            }
            elementsToProcess.push(...node.querySelectorAll('a.collapse, tr.deck'));

            elementsToProcess.forEach(el => {
                if (el.matches('a.collapse')) {
                    this.classifyCollapseIcon(el);
                } else if (el.matches('tr.deck')) {
                    el.draggable = false;
                    const clickableCell = el.querySelector('td.decktd');
                    if (clickableCell) clickableCell.style.cursor = 'pointer';
                    el.querySelectorAll('a, img').forEach(child => {
                        child.draggable = false;
                    });
                    if (clickableCell && !el.querySelector('.drag-handle')) {
                        if (!handleTemplate) {
                            handleTemplate = document.createElement('span');
                            handleTemplate.className = 'drag-handle';
                            handleTemplate.title = ONIGIRI_T('drag_to_reorder_or_move', 'Drag to reorder or move');
                            handleTemplate.innerHTML = '<svg width="12" height="12" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7.5 6a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/><path d="M7.5 13a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/><path d="M7.5 20a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/><path d="M16.5 6a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/><path d="M16.5 13a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/><path d="M16.5 20a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/></svg>';
                            handleTemplate.style.touchAction = 'none';
                        }
                        clickableCell.prepend(handleTemplate.cloneNode(true));
                    }
                }
            });
        });
        // New rows start unselected. Clearing a selection refreshes the
        // existing rows separately in clearMultiSelection/toggleMultiSelection.
        if (this._multiSelectedDecks.size) this.updateMultiSelectionVisuals();
    },

    iconUrl: function (name) {
        const pkg = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.addonPackage) || '';
        return pkg ? `/_addons/${pkg}/system_files/system_icons/unavailable_for_users/${name}.svg` : '';
    },

    closeQuickMenus: function () {
        if (this._quickMenuDismissTimer) {
            clearTimeout(this._quickMenuDismissTimer);
            this._quickMenuDismissTimer = null;
        }
        if (typeof this._quickMenuDismissCleanup === 'function') {
            const cleanup = this._quickMenuDismissCleanup;
            this._quickMenuDismissCleanup = null;
            cleanup();
        }
        document.querySelectorAll('.onigiri-quick-menu').forEach(menu => menu.remove());
        document.querySelectorAll('tr.deck.ctx-row-active').forEach(row => row.classList.remove('ctx-row-active'));
        document.body.classList.remove('ctx-menu-open');
    },

    makeMenuIcon: function (name) {
        const icon = document.createElement('span');
        icon.className = 'quick-menu-icon';
        const available = String(name || '').startsWith('available:');
        const iconName = available ? String(name).slice('available:'.length) : name;
        const pkg = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.addonPackage) || '';
        const url = available && pkg
            ? `/_addons/${pkg}/system_files/system_icons/available_for_users/${iconName}.svg`
            : this.iconUrl(iconName);
        if (url) {
            icon.style.maskImage = `url("${url}")`;
            icon.style.webkitMaskImage = `url("${url}")`;
        }
        return icon;
    },

    makeMenuDot: function (color) {
        const icon = document.createElement('span');
        icon.className = 'quick-menu-color-dot';
        icon.style.backgroundColor = color;
        return icon;
    },

    findDeckRow: function (did) {
        return Array.from(document.querySelectorAll('tr.deck[data-did]'))
            .find(row => row.dataset.did === String(did));
    },

    appendMenuItem: function (menu, item) {
        const row = document.createElement('div');
        row.className = 'quick-menu-item' + (item.danger ? ' danger' : '');
        if (item.customNode) {
            row.appendChild(item.customNode);
        } else {
            row.appendChild(item.color ? this.makeMenuDot(item.color) : this.makeMenuIcon(item.icon));
        }
        const label = document.createElement('span');
        label.textContent = item.label;
        row.appendChild(label);
        if (item.selected) {
            const check = document.createElement('span');
            check.className = 'quick-menu-check';
            check.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m5.5 12.5 4.517 5.225.4-.701a28.6 28.6 0 0 1 8.7-9.42L20 7"/></svg>';
            row.appendChild(check);
        }
        row.addEventListener('click', () => {
            this.closeQuickMenus();
            if (item.preserveScroll) {
                this.saveScrollPosition();
            }
            if (item.sortMode) {
                window.ONIGIRI_CONFIG = window.ONIGIRI_CONFIG || {};
                window.ONIGIRI_CONFIG.deckSortMode = item.sortMode;
            }
            if (item.command) pycmd(item.command);
        });
        menu.appendChild(row);
    },

    appendMenuGroup: function (menu, group) {
        const row = document.createElement('div');
        row.className = 'quick-menu-item quick-menu-group';
        row.appendChild(this.makeMenuIcon(group.icon));

        const label = document.createElement('span');
        label.textContent = group.label;
        row.appendChild(label);

        const arrow = document.createElement('span');
        arrow.className = 'quick-menu-arrow';
        arrow.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18a30.6 30.6 0 0 0 5.817-5.49.8.8 0 0 0 0-1.02A30.6 30.6 0 0 0 9 6"/></svg>';
        row.appendChild(arrow);

        const submenu = document.createElement('div');
        submenu.className = 'onigiri-quick-menu quick-menu-submenu';
        group.items.forEach(item => this.appendMenuItem(submenu, item));
        row.appendChild(submenu);
        menu.appendChild(row);
    },

    positionMenu: function (menu, x, y) {
        menu.style.left = `${x}px`;
        menu.style.top = `${y}px`;
        document.body.appendChild(menu);
        requestAnimationFrame(() => {
            const rect = menu.getBoundingClientRect();
            if (rect.right > window.innerWidth) {
                menu.style.left = `${Math.max(6, x - rect.width)}px`;
            }
            if (rect.bottom > window.innerHeight) {
                menu.style.top = `${Math.max(6, y - rect.height)}px`;
            }
        });
        if (this._quickMenuDismissTimer) {
            clearTimeout(this._quickMenuDismissTimer);
            this._quickMenuDismissTimer = null;
        }
        if (typeof this._quickMenuDismissCleanup === 'function') {
            const prevCleanup = this._quickMenuDismissCleanup;
            this._quickMenuDismissCleanup = null;
            prevCleanup();
        }
        this._quickMenuDismissTimer = setTimeout(() => {
            this._quickMenuDismissTimer = null;
            const dismiss = (event) => {
                if (event.type === 'keydown' && event.key !== 'Escape') return;
                this.closeQuickMenus();
            };
            this._quickMenuDismissCleanup = () => {
                document.removeEventListener('click', dismiss);
                document.removeEventListener('keydown', dismiss);
                window.removeEventListener('blur', dismiss);
            };
            document.addEventListener('click', dismiss);
            document.addEventListener('keydown', dismiss);
            window.addEventListener('blur', dismiss);
        }, 0);
    },

    showDeckContextMenu: function (x, y, did) {
        this.closeQuickMenus();
        const row = this.findDeckRow(did);
        if (row) row.classList.add('ctx-row-active');
        document.body.classList.add('ctx-menu-open');
        const isFavorite = !!(row && row.dataset.isFav === '1');
        const isFiltered = !!(row && row.classList.contains('is-filtered'));
        const hasSubfolders = !!(row && row.dataset.hasSubfolders === '1');
        const currentMark = row ? row.dataset.mark : '';

        const menu = document.createElement('div');
        menu.className = 'onigiri-quick-menu';

        const topActions = [
            { label: ONIGIRI_T('ctx_rename', 'Rename'), icon: 'rename', command: `onigiri_ctx_rename:${did}` },
            { label: ONIGIRI_T('add_subdeck_title', 'Add Subdeck'), icon: 'add-subdeck', command: `onigiri_ctx_subdeck:${did}` },
        ];
        if (hasSubfolders) {
            topActions.push({
                label: ONIGIRI_T('ctx_collapse_subfolders', 'Collapse All Subfolders'),
                icon: 'collapse-subfolders',
                command: `onigiri_ctx_collapse_subfolders:${did}`,
                preserveScroll: true,
            });
        }
        topActions.push(
            { label: ONIGIRI_T('ctx_move_to', 'Move To'), icon: 'move_deck', command: `onigiri_ctx_move_to:${did}` },
            { label: ONIGIRI_T('ctx_change_icon', 'Change Icon'), icon: 'edit_icon', command: `onigiri_ctx_change_icon:${did}` },
            {
                label: isFavorite ? 'Remove Favorite' : 'Favorite',
                icon: isFavorite ? 'star_cancel' : 'star_outline',
                command: `onigiri_toggle_favorite:${did}`,
            },
        );
        topActions.forEach(item => this.appendMenuItem(menu, item));

        menu.appendChild(document.createElement('hr'));

        const markerColors = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.markerColors) || {};
        const markerIcons = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.markerIcons) || {};
        const markerNames = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.markerNames) || {};
        const markerDefaults = { red: '#ff4d4f', blue: '#4f95ff', green: '#45c878', yellow: '#ffc629' };
        const nameDefaults = { red: ONIGIRI_T('marker_red', 'Red'), blue: ONIGIRI_T('marker_blue', 'Blue'), green: ONIGIRI_T('marker_green', 'Green'), yellow: ONIGIRI_T('marker_yellow', 'Yellow') };
        
        const makeMarkerCustomNode = (key, color) => {
            const iconVal = markerIcons[key] || 'default';
            if (iconVal !== 'default') {
                const el = document.createElement('span');
                el.className = 'quick-menu-color-dot';
                if (iconVal.startsWith('emoji:')) {
                    const spriteUrl = onigiriEmojiSpriteUrl(iconVal);
                    if (spriteUrl) {
                        el.style.backgroundColor = 'transparent';
                        el.style.backgroundImage = `url("${spriteUrl}")`;
                        el.style.backgroundSize = 'contain';
                        el.style.backgroundPosition = 'center';
                        el.style.backgroundRepeat = 'no-repeat';
                        el.style.borderRadius = '0';
                        el.style.boxShadow = 'none';
                    } else {
                        el.style.backgroundColor = 'transparent';
                        el.style.color = color;
                        el.style.fontSize = '14px';
                        el.style.lineHeight = '1';
                        el.style.display = 'inline-flex';
                        el.style.alignItems = 'center';
                        el.style.justifyContent = 'center';
                        el.style.boxShadow = 'none';
                        el.style.width = 'auto';
                        el.style.height = 'auto';
                        el.style.minWidth = 'auto';
                        el.style.minHeight = 'auto';
                        el.textContent = iconVal.replace('emoji:', '');
                    }
                } else {
                    const pkg = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.addonPackage) || '1011095603';
                    const iconUrl = iconVal.startsWith('system:') 
                        ? `/_addons/${pkg}/system_files/system_icons/unavailable_for_users/${iconVal.replace('system:', '')}`
                        : `/_addons/${pkg}/user_files/icons/${iconVal}`;
                    el.style.backgroundColor = color;
                    el.style.maskImage = `url("${iconUrl}")`;
                    el.style.webkitMaskImage = `url("${iconUrl}")`;
                    el.style.maskSize = 'contain';
                    el.style.webkitMaskSize = 'contain';
                    el.style.maskPosition = 'center';
                    el.style.webkitMaskPosition = 'center';
                    el.style.maskRepeat = 'no-repeat';
                    el.style.webkitMaskRepeat = 'no-repeat';
                    el.style.borderRadius = '0';
                }
                return el;
            }
            return null;
        };

        this.appendMenuGroup(menu, {
            label: ONIGIRI_T('markers', 'Markers'),
            icon: 'mark_circle',
            items: ['red', 'blue', 'green', 'yellow'].map(key => {
                const color = markerColors[key] || markerDefaults[key];
                return {
                    label: markerNames[key] || nameDefaults[key],
                    color: color,
                    customNode: makeMarkerCustomNode(key, color),
                    selected: currentMark === key,
                    command: `onigiri_ctx_mark:${did}:${key}`
                };
            }),
        });

        if (currentMark) {
            this.appendMenuItem(menu, { label: ONIGIRI_T('ctx_remove_marker', 'Remove Marker'), icon: 'remove_mark', command: `onigiri_ctx_mark:${did}:none` });
        }

        menu.appendChild(document.createElement('hr'));

        const deckActions = [];
        if (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.decklineAvailable) {
            deckActions.push({ label: ONIGIRI_T('ctx_deadline', 'Deadline'), icon: 'bolt', command: `deadlineSettings:${did}` });
        }
        if (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.fsrsHelperAvailable) {
            deckActions.push({ label: 'FSRS4Anki Helper', icon: 'fsrs_helper', command: 'onigiri_open_fsrs_helper_menu' });
        }
        if (isFiltered) {
            deckActions.push({
                label: ONIGIRI_T('rebuild', 'Rebuild'),
                icon: 'sync',
                command: `onigiri_ctx_rebuild:${did}`,
            });
        }
        deckActions.push(
            { label: ONIGIRI_T('ctx_addon_actions', 'Add-on actions') + '…', icon: 'options', command: `onigiri_ctx_addon_actions:${did}` },
            { label: ONIGIRI_T('ctx_deck_options', 'Deck Options'), icon: 'options', command: `onigiri_ctx_options:${did}` },
            { label: ONIGIRI_T('ctx_export_deck', 'Export Deck'), icon: 'export-deck', command: `onigiri_ctx_export:${did}` },
            { label: ONIGIRI_T('ctx_copy_deck_id', 'Copy Deck ID'), icon: 'copy_id', command: `onigiri_ctx_copy_id:${did}` },
            { label: ONIGIRI_T('ctx_delete_deck', 'Delete Deck'), icon: 'delete', danger: true, command: `onigiri_ctx_delete:${did}` },
        );
        deckActions.forEach(item => this.appendMenuItem(menu, item));

        this.positionMenu(menu, x, y);
    },

    showTagContextMenu: function (event, encodedTag) {
        if (event) {
            event.preventDefault();
            event.stopPropagation();
        }
        this.closeQuickMenus();
        document.body.classList.add('ctx-menu-open');

        const menu = document.createElement('div');
        menu.className = 'onigiri-quick-menu';
        this.appendMenuItem(menu, {
            label: ONIGIRI_T('ctx_change_icon', 'Change Icon'),
            icon: 'edit_icon',
            command: `onigiri_tag_change_icon:${encodedTag}`,
        });
        const x = event ? event.clientX : 0;
        const y = event ? event.clientY : 0;
        this.positionMenu(menu, x, y);
        return false;
    },

    showFavoriteDeckContextMenu: function (event, did) {
        event.preventDefault();
        event.stopPropagation();
        this.closeQuickMenus();
        document.body.classList.add('ctx-menu-open');

        const menu = document.createElement('div');
        menu.className = 'onigiri-quick-menu';
        this.appendMenuItem(menu, {
            label: ONIGIRI_T('ctx_remove_favorite', 'Remove Favorite'),
            icon: 'star_cancel',
            command: `onigiri_toggle_favorite:${did}`,
        });
        this.positionMenu(menu, event.clientX, event.clientY);
        return false;
    },

    showBulkDeckContextMenu: function (x, y) {
        this.closeQuickMenus();
        const dids = Array.from(this._multiSelectedDecks);
        if (dids.length < 2) return;
        document.body.classList.add('ctx-menu-open');
        const encodedDids = encodeURIComponent(JSON.stringify(dids));
        const bulkPayload = encodeURIComponent(JSON.stringify({ dids }));

        const menu = document.createElement('div');
        menu.className = 'onigiri-quick-menu';

        const hasAnySubfolders = dids.some((id) => {
            const row = this.findDeckRow(id);
            return !!(row && row.dataset.hasSubfolders === '1');
        });

        const bulkActions = [
            { label: `Move ${dids.length} Decks`, icon: 'move_deck', command: `onigiri_ctx_move_to:${encodedDids}` },
            { label: ONIGIRI_T('ctx_merge_decks', 'Merge Decks') + '…', icon: 'merge', command: `onigiri_ctx_bulk_merge:${bulkPayload}` },
        ];
        if (hasAnySubfolders) {
            bulkActions.push({
                label: ONIGIRI_T('ctx_collapse_subfolders', 'Collapse All Subfolders'),
                icon: 'collapse-subfolders',
                command: `onigiri_ctx_bulk_collapse_subfolders:${bulkPayload}`,
                preserveScroll: true,
            });
        }
        bulkActions.push(
            { label: ONIGIRI_T('ctx_favorite_selected', 'Favorite Selected'), icon: 'star_filled', command: `onigiri_ctx_bulk_favorite:${bulkPayload}` },
            { label: ONIGIRI_T('ctx_remove_favorites', 'Remove Favorites'), icon: 'star_cancel', command: `onigiri_ctx_bulk_unfavorite:${bulkPayload}` },
        );
        bulkActions.forEach(item => this.appendMenuItem(menu, item));

        menu.appendChild(document.createElement('hr'));
        const markerColors = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.markerColors) || {};
        const markerIcons = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.markerIcons) || {};
        const markerNames = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.markerNames) || {};
        const markerDefaults = { red: '#ff4d4f', blue: '#4f95ff', green: '#45c878', yellow: '#ffc629' };
        const nameDefaults = { red: ONIGIRI_T('marker_red', 'Red'), blue: ONIGIRI_T('marker_blue', 'Blue'), green: ONIGIRI_T('marker_green', 'Green'), yellow: ONIGIRI_T('marker_yellow', 'Yellow') };
        
        const makeMarkerCustomNodeBulk = (key, color) => {
            const iconVal = markerIcons[key] || 'default';
            if (iconVal !== 'default') {
                const el = document.createElement('span');
                el.className = 'quick-menu-color-dot';
                if (iconVal.startsWith('emoji:')) {
                    const spriteUrl = onigiriEmojiSpriteUrl(iconVal);
                    if (spriteUrl) {
                        el.style.backgroundColor = 'transparent';
                        el.style.backgroundImage = `url("${spriteUrl}")`;
                        el.style.backgroundSize = 'contain';
                        el.style.backgroundPosition = 'center';
                        el.style.backgroundRepeat = 'no-repeat';
                        el.style.borderRadius = '0';
                        el.style.boxShadow = 'none';
                    } else {
                        el.style.backgroundColor = 'transparent';
                        el.style.color = color;
                        el.style.fontSize = '14px';
                        el.style.lineHeight = '1';
                        el.style.display = 'inline-flex';
                        el.style.alignItems = 'center';
                        el.style.justifyContent = 'center';
                        el.style.boxShadow = 'none';
                        el.style.width = 'auto';
                        el.style.height = 'auto';
                        el.style.minWidth = 'auto';
                        el.style.minHeight = 'auto';
                        el.textContent = iconVal.replace('emoji:', '');
                    }
                } else {
                    const pkg = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.addonPackage) || '1011095603';
                    const iconUrl = iconVal.startsWith('system:') 
                        ? `/_addons/${pkg}/system_files/system_icons/unavailable_for_users/${iconVal.replace('system:', '')}`
                        : `/_addons/${pkg}/user_files/icons/${iconVal}`;
                    el.style.backgroundColor = color;
                    el.style.maskImage = `url("${iconUrl}")`;
                    el.style.webkitMaskImage = `url("${iconUrl}")`;
                    el.style.maskSize = 'contain';
                    el.style.webkitMaskSize = 'contain';
                    el.style.maskPosition = 'center';
                    el.style.webkitMaskPosition = 'center';
                    el.style.maskRepeat = 'no-repeat';
                    el.style.webkitMaskRepeat = 'no-repeat';
                    el.style.borderRadius = '0';
                }
                return el;
            }
            return null;
        };

        this.appendMenuGroup(menu, {
            label: ONIGIRI_T('markers', 'Markers'),
            icon: 'mark_circle',
            items: ['red', 'blue', 'green', 'yellow'].map(key => {
                const color = markerColors[key] || markerDefaults[key];
                return {
                    label: markerNames[key] || nameDefaults[key],
                    color: color,
                    customNode: makeMarkerCustomNodeBulk(key, color),
                    command: `onigiri_ctx_bulk_mark:${encodeURIComponent(JSON.stringify({ dids, mark: key }))}`
                };
            }),
        });
        this.appendMenuItem(menu, { label: ONIGIRI_T('ctx_remove_marker', 'Remove Marker'), icon: 'remove_mark', command: `onigiri_ctx_bulk_mark:${encodeURIComponent(JSON.stringify({ dids, mark: 'none' }))}` });

        menu.appendChild(document.createElement('hr'));
        this.appendMenuItem(menu, { label: ONIGIRI_T('delete_selected', 'Delete Selected'), icon: 'delete', danger: true, command: `onigiri_ctx_bulk_delete:${bulkPayload}` });
        this.positionMenu(menu, x, y);
    },

    showHomeMenu: function (button, event) {
        if (event) {
            event.preventDefault();
            event.stopPropagation();
        }
        this.closeQuickMenus();

        const menu = document.createElement('div');
        menu.className = 'onigiri-quick-menu';
        [
            { label: ONIGIRI_T('add', 'Add'), icon: 'add-card', command: 'add' },
            { label: ONIGIRI_T('browse', 'Browse'), icon: 'browse', command: 'browse' },
            { label: ONIGIRI_T('stats', 'Stats'), icon: 'stats', command: 'stats' },
            { label: ONIGIRI_T('sync', 'Sync'), icon: 'sync', command: 'sync' },
            { label: ONIGIRI_T('settings', 'Settings'), icon: 'settings', command: 'openOnigiriSettings' },
            ...(window.ONIGIRI_CONFIG?.studyToolsVisibility?.hashi_notes === false ? [] : [
                { label: ONIGIRI_T('hashi_notes_title', 'Hashi Notes'), icon: 'hashi_notes', command: 'openHashiNotes:planner' },
            ]),
            { label: ONIGIRI_T('onigiri_games', 'Onigiri Games'), icon: 'gamepad', command: 'openGamificationSettings' },
            { label: ONIGIRI_T('get_shared', 'Get Shared'), icon: 'get_shared', command: 'shared' },
            { label: ONIGIRI_T('create_deck', 'Create Deck'), icon: 'add-deck', command: 'onigiri_create_deck' },
            { label: ONIGIRI_T('import_file', 'Import File'), icon: 'import_file', command: 'import' },
        ].forEach(item => this.appendMenuItem(menu, item));

        const rect = button.getBoundingClientRect();
        this.positionMenu(menu, rect.left, rect.bottom + 6);
    },

    showReadyMenu: function (button, event) {
        if (event) {
            event.preventDefault();
            event.stopPropagation();
        }
        this.closeQuickMenus();

        const menu = document.createElement('div');
        menu.className = 'onigiri-quick-menu onigiri-ready-quick-menu';
        [
            { label: ONIGIRI_T('ready_inbox', 'Inbox'), icon: 'available:lucide-inbox', command: 'onigiri_ready:inbox' },
            { label: ONIGIRI_T('ready_warm_up', 'Warm up'), icon: 'available:lucide-flame', command: 'onigiri_ready:warm_up' },
            { label: ONIGIRI_T('ready_today', 'Today'), icon: 'available:lucide-calendar-check', command: 'onigiri_ready:today' },
            { label: ONIGIRI_T('ready_cool_down', 'Cool-Down'), icon: 'available:lucide-droplet', command: 'onigiri_ready:cool_down' },
        ].forEach(item => this.appendMenuItem(menu, item));

        const rect = button.getBoundingClientRect();
        this.positionMenu(menu, rect.left, rect.bottom + 6);
    },

    showSortMenu: function (button, event) {
        if (event) {
            event.preventDefault();
            event.stopPropagation();
        }
        this.closeQuickMenus();

        const current = (window.ONIGIRI_CONFIG && window.ONIGIRI_CONFIG.deckSortMode) || 'default';
        const menu = document.createElement('div');
        menu.className = 'onigiri-quick-menu';

        [
            { label: ONIGIRI_T('sort_default_order', 'Default order'), icon: 'sort_default', mode: 'default' },
            { label: ONIGIRI_T('sort_a_to_z', 'A to Z'), icon: 'sort_custom', mode: 'alphabetical_az' },
            { label: ONIGIRI_T('sort_z_to_a', 'Z to A'), icon: 'sort_custom', mode: 'alphabetical_za' },
            { label: ONIGIRI_T('sort_most_due', 'Most due'), icon: 'sort_most_reviews', mode: 'most_due' },
            { label: ONIGIRI_T('sort_most_new', 'Most new'), icon: 'sort_most_new', mode: 'most_new' },
            { label: ONIGIRI_T('sort_most_reviews', 'Most reviews'), icon: 'stats', mode: 'most_reviews' },
            { label: ONIGIRI_T('sort_favorites_first', 'Favorites first'), icon: 'star_outline', mode: 'favorites_first' },
            { label: ONIGIRI_T('sort_custom_order', 'Custom order'), icon: 'sort_custom', mode: 'custom' },
        ].forEach(item => this.appendMenuItem(menu, {
            label: item.label,
            icon: item.icon,
            selected: item.mode === current,
            sortMode: item.mode,
            command: `onigiri_sort:${item.mode}`,
        }));

        const rect = button.getBoundingClientRect();
        this.positionMenu(menu, rect.left, rect.bottom + 6);
    },

    /** Applies open/closed state classes to a collapse icon. */
    classifyCollapseIcon: function (el) {
        if (el.dataset.onigiriClassified) return;
        el.dataset.onigiriClassified = 'true';
        el.classList.remove('state-open', 'state-closed');

        if (el.textContent.trim() === '-') {
            el.classList.add('state-open');
        } else {
            el.classList.add('state-closed');
        }
        el.textContent = '';
    },
};

// Small stable bridge used by controller integrations. Keeping this separate
// from the larger engine object avoids coupling callers to internal methods.
window.OnigiriController = {
    moveDeck: (delta) => window.OnigiriEngine.moveDeck(delta),
    selectDeck: () => window.OnigiriEngine.selectDeck(),
    toggleProfile: () => window.OnigiriEngine.toggleProfile(),
    closeProfile: () => window.OnigiriEngine.closeProfile(),
};

// Initialize the engine once the DOM is ready.
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => OnigiriEngine.init());
} else {
    OnigiriEngine.init();
}
