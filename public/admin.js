(() => {
    const $ = window.jQuery;
    if (!$) throw new Error('jQuery must load before the Eudapolis admin application.');

    const pageMeta = {
        overview: { title: 'Overview', context: 'Eudapolis game operations' },
        lessons: { title: 'Lessons', context: 'Create, review, and publish learning content' },
        buildings: { title: 'Buildings', context: 'Maintain the city building catalog' },
        players: { title: 'Players', context: 'Manage player profiles and inspect saved progress' }
    };
    const sidebar = $('#adminSidebar');
    const scrim = $('#sidebarScrim');
    const toast = $('#adminToast');
    let toastTimer;

    function emit(name, detail) {
        window.dispatchEvent(new CustomEvent(name, { detail }));
    }

    function showToast(message) {
        toast.text(message).removeClass('hidden');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.addClass('hidden'), 3200);
    }

    function closeMobileMenu() {
        sidebar.removeClass('is-open');
        scrim.removeClass('is-open');
    }

    function showPage(page) {
        if (!pageMeta[page]) return;
        $('.page-view').each(function () {
            $(this).prop('hidden', $(this).attr('data-page') !== page);
        });
        $('[data-page-link]').each(function () {
            const $link = $(this);
            if ($link.attr('data-page-link') === page && $link.hasClass('sidebar-link')) {
                $link.attr('aria-current', 'page');
            } else if ($link.hasClass('sidebar-link')) {
                $link.removeAttr('aria-current');
            }
        });
        $('#breadcrumbCurrent').text(pageMeta[page].title);
        $('#headerContext').text(pageMeta[page].context);
        $('#globalSearch').val('').prop('placeholder', page === 'overview' ? 'Search current table…' : `Search ${page}…`);
        closeMobileMenu();
        window.history.replaceState(null, '', `#${page}`);
        emit('eudapolis:page-change', { page });
    }

    function openModal(id) {
        const $modal = $(`#${$.escapeSelector(id)}`);
        if (!$modal.length) return;
        $modal.addClass('is-open');
        $('body').addClass('overflow-hidden');
        const focusable = $modal.find('input:not([type="hidden"]), select, textarea, button').get(0);
        if (focusable) setTimeout(() => focusable.focus(), 20);
    }

    function closeModal(modal) {
        const $modal = $(modal);
        if (!$modal.length) return;
        $modal.removeClass('is-open');
        if (!$('.modal-backdrop.is-open').length) $('body').removeClass('overflow-hidden');
    }

    function setPlayerDetail(data) {
        const values = {
            playerDetailId: data.id || '—',
            playerDetailName: data.name || '—',
            playerDetailCreated: data.created || '—',
            playerDetailEmail: data.email || '—',
            playerDetailLoginEmail: data.loginEmail || '—',
            playerDetailGoogleSub: data.googleSub || 'Not linked',
            playerDetailRevision: data.revision || '0'
        };
        Object.entries(values).forEach(([id, value]) => $(`#${$.escapeSelector(id)}`).text(value));

        let stateText = data.gameState || '';
        try {
            stateText = stateText ? JSON.stringify(JSON.parse(stateText), null, 2) : 'No game state available.';
        } catch {
            stateText = 'Invalid JSON returned by the API.';
        }
        $('#playerDetailGameState').text(stateText);
    }

    function emitFilterChange() {
        const page = $('.page-view:not([hidden])').attr('data-page');
        const idsByPage = {
            lessons: ['lessonStatusFilter', 'lessonDifficultyFilter', 'lessonLanguageFilter'],
            buildings: ['buildingLanguageFilter', 'buildingCreatorFilter'],
            players: ['playerProviderFilter']
        };
        const filters = Object.fromEntries((idsByPage[page] || []).map(id => [id, $(`#${$.escapeSelector(id)}`).val() ?? '']));
        emit('eudapolis:filters-change', { page, filters });
    }

    $(document).on('click', function (event) {
        const $target = $(event.target);
        const $pageLink = $target.closest('[data-page-link]');
        if ($pageLink.length) {
            event.preventDefault();
            showPage($pageLink.attr('data-page-link'));
            return;
        }
        const $openButton = $target.closest('[data-open-modal]');
        if ($openButton.length) {
            openModal($openButton.attr('data-open-modal'));
            return;
        }
        const $closeButton = $target.closest('[data-close-modal]');
        if ($closeButton.length) {
            closeModal($closeButton.closest('.modal-backdrop'));
            return;
        }
        if ($target.hasClass('modal-backdrop')) closeModal($target);

        const $playerButton = $target.closest('[data-open-player]');
        if ($playerButton.length) {
            setPlayerDetail({
                id: $playerButton.attr('data-id'),
                name: $playerButton.attr('data-name'),
                created: $playerButton.attr('data-created'),
                email: $playerButton.attr('data-email'),
                loginEmail: $playerButton.attr('data-login-email'),
                googleSub: $playerButton.attr('data-google-sub'),
                revision: $playerButton.attr('data-revision'),
                gameState: $playerButton.attr('data-game-state')
            });
            openModal('playerModal');
        }
    });

    $('#mobileMenuButton').on('click', function () {
        sidebar.addClass('is-open');
        scrim.addClass('is-open');
    });
    scrim.on('click', closeMobileMenu);
    $(document).on('keydown', function (event) {
        if (event.key === 'Escape') {
            $('.modal-backdrop.is-open').each(function () { closeModal(this); });
            closeMobileMenu();
        }
        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
            event.preventDefault();
            $('#globalSearch').trigger('focus');
        }
    });

    $('#globalSearch').on('input', function () {
        const page = $('.page-view:not([hidden])').attr('data-page');
        const query = $(this).val().trim().toLowerCase();
        const tableId = { lessons: 'lessonsTableBody', buildings: 'buildingsTableBody', players: 'playersTableBody' }[page];
        if (!tableId) return;
        $(`#${$.escapeSelector(tableId)} tr`).each(function () {
            const $row = $(this);
            if ($row.find('td[colspan]').length) return;
            $row.prop('hidden', Boolean(query) && !$row.text().toLowerCase().includes(query));
        });
        emit('eudapolis:search', { page, query });
    });

    [
        'lessonStatusFilter', 'lessonDifficultyFilter', 'lessonLanguageFilter',
        'buildingLanguageFilter', 'buildingCreatorFilter', 'playerProviderFilter'
    ].forEach(id => $(`#${$.escapeSelector(id)}`).on('input change', emitFilterChange));

    $('[data-admin-form]').on('submit', function (event) {
        event.preventDefault();
        const $form = $(this);
        const payload = Object.fromEntries($form.serializeArray().map(({ name, value }) => [name, value]));
        const jsonFields = $form.attr('data-admin-form') === 'lesson'
            ? ['impact_scores', 'content_json', 'answer_key_json', 'metadata_json']
            : ['impact_scores', 'metadata_json'];
        try {
            jsonFields.forEach(key => {
                if (payload[key] === undefined || payload[key].trim() === '') throw new Error(`${key} is required.`);
                payload[key] = JSON.parse(payload[key]);
            });
        } catch (error) {
            showToast(`Check JSON fields: ${error.message}`);
            return;
        }
        emit(`eudapolis:save-${$form.attr('data-admin-form')}`, payload);
        showToast('Form validated. Connect the save event to your admin API in admin.js.');
    });

    $('#currentYear').text(new Date().getFullYear());
    const initialPage = window.location.hash.replace('#', '');
    showPage(pageMeta[initialPage] ? initialPage : 'overview');

    window.EudapolisAdminUI = {
        showPage,
        openModal,
        closeModal,
        showToast,
        setMetric(id, value) {
            $(`#${$.escapeSelector(id)}`).text(value ?? '—');
        },
        setAdminIdentity(name, email) {
            if (name) $('#adminUserName').text(name);
            if (email) $('#adminUserEmail').text(email);
        }
    };
})();