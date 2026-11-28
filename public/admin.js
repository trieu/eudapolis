(() => {
    const $ = window.jQuery;
    if (!$) throw new Error('jQuery must load before the Eudapolis admin application.');
    const Handlebars = window.Handlebars;
    if (!Handlebars) throw new Error('Handlebars must load before the Eudapolis admin application.');

    const templates = new Map(Array.from(
        document.querySelectorAll('script[type="text/x-handlebars-template"]'),
        element => [element.id, Handlebars.compile(element.innerHTML.trim())]
    ));

    function renderTemplate(templateId, data = {}) {
        const template = templates.get(templateId);
        if (!template) throw new Error(`Missing Handlebars template: ${templateId}`);
        return template(data);
    }

    const pageMeta = {
        overview: { title: 'Overview', context: 'Eudapolis game operations' },
        lessons: { title: 'Lessons', context: 'Create, review, and publish learning content' },
        buildings: { title: 'Buildings', context: 'Maintain the city building catalog' },
        players: { title: 'Players', context: 'Manage player profiles and inspect saved progress' }
    };
    const roleNames = { 1: 'Normal user', 2: 'Moderator', 3: 'Admin' };
    const sidebar = $('#adminSidebar');
    const scrim = $('#sidebarScrim');
    const mobileMenuButton = $('#mobileMenuButton');
    const toast = $('#adminToast');
    const updateViewportHeight = () => {
        const viewportHeight = window.visualViewport?.height || window.innerHeight;
        document.documentElement.style.setProperty('--viewport-height', `${Math.round(viewportHeight)}px`);
    };
    updateViewportHeight();
    window.visualViewport?.addEventListener('resize', updateViewportHeight, { passive: true });
    window.addEventListener('resize', updateViewportHeight, { passive: true });
    let toastTimer;
    let adminProfile = null;
    let csrfToken = '';
    let lessonPage = 1;
    let lessonPages = 1;
    const lessonPageSize = 12;
    let buildingPage = 1;
    let buildingPages = 1;
    const buildingPageSize = 12;
    let profilePage = 1;
    const profilePageSize = 10;
    let profilePages = 1;
    let lessonsById = new Map();
    let buildingsById = new Map();
    const buildingLanguages = new Set();
    let profilesById = new Map();
    let pendingDeletion = null;
    let pendingPasswordReset = null;
    let pendingCopy = null;
    let lessonMediaPreviewObjectUrl = null;

    function buildingImpactMarkup(scores) {
        const entries = Object.entries(scores || {}).map(([metric, value]) => ({
            metric,
            label: metric.replace(/[_-]+/g, ' ').replace(/\b[a-z]/g, letter => letter.toUpperCase()),
            style: {
                wellbeing: 'building-impact-wellbeing',
                wealth: 'building-impact-wealth',
                happiness: 'building-impact-happiness'
            }[metric.toLowerCase()] || 'building-impact-default',
            icon: {
                wellbeing: 'bi-heart-pulse',
                wealth: 'bi-graph-up-arrow',
                happiness: 'bi-emoji-smile'
            }[metric.toLowerCase()] || 'bi-bar-chart',
            value: typeof value === 'number' && Number.isFinite(value)
                ? `${value > 0 ? '+' : ''}${new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value)}`
                : JSON.stringify(value)
        }));
        return new Handlebars.SafeString(renderTemplate('admin-template-building-impact', { scores: entries }));
    }

    function languageBadge(languageCode) {
        const code = String(languageCode ?? '');
        const normalizedCode = code.toLowerCase();
        const languageNames = { en: 'English', vi: 'Vietnamese' };
        return new Handlebars.SafeString(renderTemplate('admin-template-language-badge', {
            code: code ? code.toUpperCase() : '—',
            name: languageNames[normalizedCode] || (code ? code.toUpperCase() : 'Unknown language')
        }));
    }

    function lessonDifficultyBadge(difficulty) {
        const presentations = {
            easy: { label: 'Easy', style: 'bg-emerald-50 text-emerald-700 ring-emerald-200' },
            medium: { label: 'Medium', style: 'bg-amber-50 text-amber-700 ring-amber-200' },
            hard: { label: 'Hard', style: 'bg-rose-50 text-rose-700 ring-rose-200' }
        };
        const normalizedDifficulty = String(difficulty ?? '').toLowerCase();
        const presentation = presentations[normalizedDifficulty] || {
            label: difficulty || 'Unknown',
            style: 'bg-slate-100 text-slate-600 ring-slate-200'
        };
        return new Handlebars.SafeString(renderTemplate('admin-template-lesson-difficulty', presentation));
    }

    function creatorBadge(creatorType) {
        const presentations = {
            ai: { label: 'AI', icon: 'bi-stars', style: 'bg-violet-50 text-violet-700 ring-violet-200' },
            human: { label: 'Human', icon: 'bi-person', style: 'bg-sky-50 text-sky-700 ring-sky-200' },
            system: { label: 'System', icon: 'bi-gear', style: 'bg-slate-100 text-slate-600 ring-slate-200' }
        };
        const normalizedCreatorType = String(creatorType ?? '').toLowerCase();
        const presentation = presentations[normalizedCreatorType] || {
            label: creatorType || 'Unknown',
            icon: 'bi-person-badge',
            style: 'bg-slate-100 text-slate-600 ring-slate-200'
        };
        return new Handlebars.SafeString(renderTemplate('admin-template-creator-badge', presentation));
    }

    function buildingPurposeMarkup(purpose) {
        return new Handlebars.SafeString(renderTemplate('admin-template-building-purpose', { purpose }));
    }

    function buildingCategoryMarkup(categoryCode) {
        return new Handlebars.SafeString(renderTemplate('admin-template-building-category', {
            code: categoryCode || 'uncategorized'
        }));
    }

    function statusBadge(status) {
        const styles = {
            draft: 'bg-amber-50 text-amber-700 ring-amber-200',
            published: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
            archived: 'bg-slate-100 text-slate-600 ring-slate-200'
        };
        return new Handlebars.SafeString(renderTemplate('admin-template-status-badge', {
            label: status,
            style: styles[status] || 'bg-slate-100 text-slate-600 ring-slate-200'
        }));
    }

    function profileStatusBadge(status) {
        const presentations = {
            0: { label: 'Pending', style: 'bg-amber-50 text-amber-700 ring-amber-200' },
            1: { label: 'Active', style: 'bg-emerald-50 text-emerald-700 ring-emerald-200' },
            2: { label: 'Inactive', style: 'bg-slate-100 text-slate-600 ring-slate-200' },
            3: { label: 'Banned', style: 'bg-rose-50 text-rose-700 ring-rose-200' }
        };
        const presentation = presentations[status] || presentations[0];
        return new Handlebars.SafeString(renderTemplate('admin-template-profile-status-badge', presentation));
    }

    function formatAdminDate(value) {
        if (!value) return '—';
        const date = new Date(value);
        return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
    }

    function roleBadge(role) {
        const styles = {
            1: 'bg-slate-100 text-slate-600 ring-slate-200',
            2: 'bg-amber-50 text-amber-700 ring-amber-200',
            3: 'bg-violet-50 text-violet-700 ring-violet-200'
        };
        return new Handlebars.SafeString(renderTemplate('admin-template-role-badge', {
            style: styles[role] || styles[1],
            label: roleNames[role] || 'Unknown'
        }));
    }

    function tableAction(type, id, label, icon, tone = '') {
        const actionClass = type === 'delete' ? 'btn-danger' : 'btn-secondary';
        const labels = { edit: 'Edit', copy: 'Copy', delete: 'Delete', 'reset-password': 'Reset password' };
        return new Handlebars.SafeString(renderTemplate('admin-template-table-action', {
            actionClass,
            tone,
            type,
            label,
            id,
            icon,
            actionLabel: labels[type]
        }));
    }

    async function apiRequest(url, options = {}) {
        const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
        const headers = {
            Accept: 'application/json',
            ...(options.body && !isFormData ? { 'Content-Type': 'application/json' } : {}),
            ...options.headers
        };
        const response = await fetch(url, { credentials: 'same-origin', ...options, headers });
        const contentType = response.headers.get('content-type') || '';
        const payload = contentType.includes('application/json') ? await response.json() : null;
        if (!response.ok) {
            const detail = typeof payload?.detail === 'string' ? payload.detail : `HTTP ${response.status}`;
            const error = new Error(detail);
            error.status = response.status;
            throw error;
        }
        return payload;
    }

    async function refreshCsrf() {
        csrfToken = (await apiRequest('/api/auth/csrf')).csrfToken;
        return csrfToken;
    }

    function showToast(message) {
        toast.text(message).removeClass('hidden');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.addClass('hidden'), 3200);
    }

    function setAdminProfileDetails(profile) {
        $('#adminProfileName').text(profile?.name || profile?.display_name || '—');
        $('#adminProfileRole').text(roleNames[profile?.profile_role] || 'Unknown');
        $('#adminProfileEmail').text(profile?.email || profile?.local_email || '—');
        $('#adminProfileId').text(profile?.id || '—');
    }

    function toggleSearchClear() {
        $('#globalSearchClear').prop('hidden', !$('#globalSearch').val().trim());
    }

    function closeMobileMenu() {
        sidebar.removeClass('is-open');
        scrim.removeClass('is-open');
        mobileMenuButton.attr('aria-expanded', 'false');
        scrim.attr('aria-hidden', 'true');
        document.body.classList.remove('admin-mobile-menu-open');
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
        toggleSearchClear();
        closeMobileMenu();
        window.history.replaceState(null, '', `#${page}`);
        if (!adminProfile) return;
        if (page === 'lessons') void loadLessons();
        if (page === 'buildings') void loadBuildings();
        if (page === 'players' && adminProfile?.profile_role >= 2) void loadProfiles();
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
        if (!$modal.length || $modal.is('#adminLoginModal')) return;
        if ($modal.is('#resetPasswordModal')) {
            $('#resetPasswordForm')[0].reset();
            $('#resetPasswordError').text('').prop('hidden', true);
            $('#resetPasswordTarget').text('');
            pendingPasswordReset = null;
        }
        $modal.removeClass('is-open');
        if (!$('.modal-backdrop.is-open').length) $('body').removeClass('overflow-hidden');
    }

    function renderPerformanceReport(state) {
        const snapshot = state || {};
        const placements = Array.isArray(snapshot.placements)
            ? snapshot.placements
            : Array.isArray(snapshot.map) ? snapshot.map : [];
        const mastery = snapshot.mastery && typeof snapshot.mastery === 'object'
            ? snapshot.mastery
            : snapshot.done && typeof snapshot.done === 'object' ? snapshot.done : {};
        const scores = Object.values(mastery).filter(score => Number.isFinite(Number(score))).map(Number);
        const mastered = scores.filter(score => score >= 3).length;
        const average = scores.length ? (scores.reduce((total, score) => total + score, 0) / scores.length).toFixed(1) : '—';
        const buildings = placements.reduce((counts, placement) => {
            const type = Array.isArray(placement) ? placement[2] : placement?.type;
            if (type) counts[type] = (counts[type] || 0) + 1;
            return counts;
        }, {});
        const buildingCount = placements.length;
        const attempts = Number.isFinite(Number(snapshot.simulationAttemptCount)) ? Number(snapshot.simulationAttemptCount) : 0;
        const score = Number.isFinite(Number(snapshot.previousSimulationScore)) ? Number(snapshot.previousSimulationScore) : null;
        const notes = Array.isArray(snapshot.notes) ? snapshot.notes.length : 0;
        const energy = Number.isFinite(Number(snapshot.energy)) ? Number(snapshot.energy) : null;
        $('#playerPerformanceLessons').text(scores.length);
        $('#playerPerformanceMastery').text(scores.length ? `${mastered}/${scores.length}` : '—');
        $('#playerPerformanceBuildings').text(buildingCount);
        $('#playerPerformanceEnergy').text(energy === null ? '—' : energy);
        $('#playerPerformanceAttempts').text(attempts);
        $('#playerPerformanceScore').text(score === null ? '—' : `${score}/100`);
        const report = [
            `${mastered} of ${scores.length || 0} tracked lessons reached passing mastery (3/6 or higher); average mastery: ${average}.`,
            `${buildingCount} building${buildingCount === 1 ? '' : 's'} placed across ${Object.keys(buildings).length} type${Object.keys(buildings).length === 1 ? '' : 's'}.`,
            `${notes} saved lesson note${notes === 1 ? '' : 's'} and ${attempts} simulation attempt${attempts === 1 ? '' : 's'} recorded.`,
            score === null ? 'No completed simulation score is stored in this snapshot.' : `Latest completed simulation score: ${score}/100.`
        ];
        $('#playerPerformanceReport').html(renderTemplate('admin-template-player-performance', { items: report }));
    }

    function setPlayerDetail(data) {
        const values = {
            playerDetailId: data.id || '—',
            playerDetailName: data.display_name || '—',
            playerDetailCreated: formatAdminDate(data.created_at),
            playerDetailUpdated: formatAdminDate(data.updated_at),
            playerDetailLastLogin: formatAdminDate(data.last_login_at),
            playerDetailEmail: data.email || '—',
            playerDetailLoginEmail: data.login_email || '—',
            playerDetailGoogleSub: data.google_sub || 'Not linked',
            playerDetailRole: roleNames[data.profile_role] || 'Unknown',
            playerDetailStatus: profileStatusBadge(data.profile_status),
            playerDetailRevision: data.game_state_revision || '0'
        };
        Object.entries(values).forEach(([id, value]) => $(`#${$.escapeSelector(id)}`).text(value));
        const state = data.game_state;
        $('#playerDetailGameState').val(state ? JSON.stringify(state, null, 2) : 'No game state available.');
        $('#playerGameStateCopy').prop('disabled', !state);
        renderPerformanceReport(state);
    }

    function showLoginError(message) {
        $('#adminLoginError').text(message).removeClass('hidden');
    }

    function setRoleVisibility() {
        $('[data-required-role="admin"]').prop('hidden', adminProfile?.profile_role !== 3);
        $('[data-required-role="manager"]').prop('hidden', adminProfile?.profile_role < 2);
        $('#sidebarPlayerCount').text(adminProfile?.profile_role >= 2 ? '—' : '');
    }

    async function signIn(email, password) {
        $('#adminLoginSubmit').prop('disabled', true);
        $('#adminLoginError').addClass('hidden');
        try {
            await refreshCsrf();
            const result = await apiRequest('/api/auth/login', {
                method: 'POST',
                body: JSON.stringify({ email, password, csrfToken })
            });
            if (![2, 3].includes(result.profile_role)) {
                throw new Error('This account does not have administration access.');
            }
            adminProfile = result;
            setAdminProfileDetails(result);
            $('#adminLoginModal').removeClass('is-open');
            $('body').removeClass('overflow-hidden');
            $('#adminUserName').text(result.name || result.email || 'Administrator');
            $('#adminUserEmail').text(result.email || result.local_email || 'Admin account');
            setRoleVisibility();
            await loadWorkspace();
        } catch (error) {
            showLoginError(error.message);
        } finally {
            $('#adminLoginSubmit').prop('disabled', false);
        }
    }

    async function loadWorkspace() {
        try {
            await Promise.all([loadSummary(), loadInsights(), loadLessonCategories()]);
            await Promise.all([loadLessons(), loadBuildings()]);
            if (adminProfile.profile_role >= 2) await loadProfiles();
        } catch (error) {
            if (error.status === 401 || error.status === 403) {
                adminProfile = null;
                openModal('adminLoginModal');
            } else {
                showToast(`Unable to load administration data: ${error.message}`);
            }
        }
    }

    async function loadLessonCategories() {
        const categories = await apiRequest('/api/system/building-categories');
        const select = $('#lessonUnlockCategory')[0];
        select.replaceChildren(new Option('No category', ''));
        categories.forEach(category => select.add(new Option(category.name, category.id)));
    }

    async function loadSummary() {
        const data = await apiRequest('/api/system/summary');
        $('#lessonTotal').text(data.lessons.total);
        $('#lessonDraftCount').text(data.lessons.draft);
        $('#lessonPublishedCount').text(data.lessons.published);
        $('#lessonArchivedCount').text(data.lessons.archived);
        $('#buildingTotal').text(data.buildings.total);
        $('#buildingLanguageCount').text(data.buildings.languages);
        $('#buildingCreatorCount').text(data.buildings.creator_types);
        $('#sidebarLessonCount').text(data.lessons.total);
        $('#sidebarBuildingCount').text(data.buildings.total);
        $('#sidebarPlayerCount').text(data.profiles.total);
        $('#overviewPlayerCount, #playerTotal').text(data.profiles.total);
        $('#overviewLessonCount').text(data.lessons.total);
        $('#overviewPublishedCount').text(data.lessons.published);
        $('#overviewBuildingCount').text(data.buildings.total);
        $('#playerGoogleCount').text('—');
        $('#playerGameStateCount').text('—');
    }

    async function loadInsights() {
        const $leaderboardBody = $('#insightLeaderboardBody');
        $leaderboardBody.attr('aria-busy', 'true');
        const data = await apiRequest('/api/system/insights')
            .finally(() => $leaderboardBody.attr('aria-busy', 'false'));
        const lessonStatusStyles = {
            published: 'bg-emerald-500',
            draft: 'bg-amber-500',
            archived: 'bg-slate-400'
        };
        const lessonStatusItems = data.lessons.status.map(item => ({
            ...item,
            colorClass: lessonStatusStyles[item.label] || 'bg-slate-400'
        }));
        $('#insightsUpdatedAt').text(`Report generated ${new Date(data.generated_at).toLocaleString()}`);
        $('#insightLessonTotal').text(data.lessons.total);
        $('#insightLessonPublishedRate').text(`${data.lessons.published_rate}%`);
        $('#insightLessonCoverageNote').text(`${data.lessons.published_languages} of ${data.lessons.language_count} languages have published lessons.`);
        $('#insightLessonStatus').html(renderTemplate('admin-template-insight-lesson-status', { items: lessonStatusItems }));
        $('#insightLessonLanguages').html(renderTemplate('admin-template-insight-lesson-languages', { items: data.lessons.languages }));
        $('#insightLessonDifficulties').html(renderTemplate('admin-template-insight-lesson-difficulties', { items: data.lessons.difficulties }));

        $('#insightBuildingTotal').text(data.buildings.total);
        $('#insightBuildingCategoryCount').text(data.buildings.category_count);
        $('#insightBuildingLanguages').html(renderTemplate('admin-template-insight-building-languages', { items: data.buildings.languages }));
        $('#insightBuildingCategories').html(renderTemplate('admin-template-insight-building-categories', { items: data.buildings.categories }));
        const uncategorized = data.buildings.uncategorized;
        const additional = data.buildings.remaining_categories;
        $('#insightBuildingUncategorized').text(
            `${uncategorized} uncategorized entr${uncategorized === 1 ? 'y' : 'ies'}${additional ? ` · ${additional} additional categor${additional === 1 ? 'y' : 'ies'} not shown` : ''}`
        );

        $('#insightScoredPlayers').text(data.leaderboard_summary.scored_players);
        $('#insightScoredRuns').text(data.leaderboard_summary.scored_simulations);
        $('#insightAverageScore').text(data.leaderboard_summary.average_score ?? '—');
        const leaderboardItems = data.leaderboard.map(item => ({
            ...item,
            singleRun: item.scored_simulations === 1,
            latestDate: item.last_simulation_at ? new Date(item.last_simulation_at).toLocaleDateString() : ''
        }));
        $('#insightLeaderboardBody')
            .html(renderTemplate('admin-template-insight-leaderboard', { items: leaderboardItems }))
            .attr('aria-busy', 'false');
    }

    $('#insightsRefresh').on('click', function () {
        const $button = $(this);
        $button.prop('disabled', true);
        void loadInsights()
            .catch(error => showToast(`Unable to refresh reports: ${error.message}`))
            .finally(() => $button.prop('disabled', false));
    });

    function lessonQuery() {
        const params = new URLSearchParams({
            page: String(lessonPage),
            page_size: String(lessonPageSize)
        });
        const values = {
            status: $('#lessonStatusFilter').val(),
            difficulty: $('#lessonDifficultyFilter').val(),
            language_code: $('#lessonLanguageFilter').val(),
            search: $('#globalSearch').val().trim()
        };
        Object.entries(values).forEach(([key, value]) => { if (value) params.set(key, value); });
        return params;
    }

    function renderLessons(data) {
        lessonsById = new Map(data.items.map(item => [String(item.id), item]));
        const items = data.items.map(item => ({
            ...item,
            languageMarkup: languageBadge(item.language_code),
            difficultyMarkup: lessonDifficultyBadge(item.difficulty),
            creatorMarkup: creatorBadge(item.creator_type),
            statusMarkup: statusBadge(item.status),
            editAction: tableAction('edit', item.id, 'lesson', 'bi-pencil-square'),
            copyAction: tableAction('copy', item.id, 'lesson', 'bi-copy'),
            deleteAction: tableAction('delete', item.id, 'lesson', 'bi-trash3')
        }));
        $('#lessonsTableBody')
            .html(renderTemplate('admin-template-lessons-table', { items }))
            .attr('aria-busy', 'false');
        lessonPages = data.pages;
        $('#lessonPaginationInfo').text(`Page ${data.page} of ${data.pages} · ${data.total} lessons`);
        $('#lessonPrevious').prop('disabled', data.page <= 1);
        $('#lessonNext').prop('disabled', data.page >= data.pages);
        const languages = [...new Set(data.items.map(item => item.language_code))];
        const currentLanguage = $('#lessonLanguageFilter').val();
        $('#lessonLanguageFilter').html(renderTemplate('admin-template-language-options', { languages })).val(currentLanguage);
    }

    async function loadLessons() {
        const $tableBody = $('#lessonsTableBody');
        $tableBody.attr('aria-busy', 'true');
        try {
            renderLessons(await apiRequest(`/api/system/lessons?${lessonQuery()}`));
        } finally {
            $tableBody.attr('aria-busy', 'false');
        }
    }

    function renderBuildings(data) {
        const items = data.items;
        const hasActiveFilters = Boolean(
            $('#buildingLanguageFilter').val()
            || $('#buildingCategoryPurposeCodeFilter').val()
            || $('#buildingCreatorFilter').val().trim()
            || $('#globalSearch').val().trim()
        );
        buildingsById = new Map(items.map(item => [item.key, item]));
        items.forEach(item => Object.keys(item.language_json).forEach(language => buildingLanguages.add(language)));
        $('#buildingResultsInfo').text(
            `${data.total} ${data.total === 1 ? 'building entry' : 'building entries'}${hasActiveFilters ? ' match your filters' : ' in the catalog'}`
        );
        buildingPages = data.pages;
        $('#buildingPaginationInfo').text(`Page ${data.page} of ${data.pages} · ${data.total} building ${data.total === 1 ? 'entry' : 'entries'}`);
        $('#buildingPrevious').prop('disabled', data.page <= 1);
        $('#buildingNext').prop('disabled', data.page >= data.pages);
        $('#buildingClearFilters').prop('hidden', !hasActiveFilters);
        const buildingItems = items.map(item => ({
            ...item,
            languageMarkup: Object.keys(item.language_json).map(languageBadge).join(' '),
            categoryMarkup: buildingCategoryMarkup(item.purpose),
            purposeMarkup: buildingPurposeMarkup(item.purpose),
            creatorMarkup: creatorBadge(item.creator_type),
            impactMarkup: buildingImpactMarkup(item.impact_scores),
            editAction: tableAction('edit', item.key, 'building', 'bi-pencil-square'),
            copyAction: tableAction('copy', item.key, 'building', 'bi-copy'),
            deleteAction: tableAction('delete', item.key, 'building', 'bi-trash3')
        }));
        $('#buildingsTableBody').html(renderTemplate('admin-template-buildings-table', {
            items: buildingItems,
            hasActiveFilters
        }));
        const languages = [...buildingLanguages];
        const currentLanguage = $('#buildingLanguageFilter').val();
        if (currentLanguage && !languages.includes(currentLanguage)) languages.push(currentLanguage);
        languages.sort((left, right) => left.localeCompare(right));
        $('#buildingLanguageFilter').html(renderTemplate('admin-template-language-options', { languages })).val(currentLanguage);
        const currentCategory = $('#buildingCategoryPurposeCodeFilter').val();
        $('#buildingCategoryPurposeCodeFilter')
            .html(renderTemplate('admin-template-category-purpose-code-options', {
                categoryCodes: data.category_purpose_codes
            }))
            .val(currentCategory);
    }

    async function loadBuildings() {
        const params = new URLSearchParams();
        const values = {
            page: String(buildingPage),
            page_size: String(buildingPageSize),
            language_code: $('#buildingLanguageFilter').val(),
            category_purpose_code: $('#buildingCategoryPurposeCodeFilter').val(),
            creator_type: $('#buildingCreatorFilter').val(),
            search: $('#globalSearch').val().trim()
        };
        Object.entries(values).forEach(([key, value]) => {
            if (value || key === 'page' || key === 'page_size') params.set(key, value);
        });
        const $tableBody = $('#buildingsTableBody');
        $tableBody.attr('aria-busy', 'true');
        try {
            let data = await apiRequest(`/api/system/buildings?${params}`);
            if (buildingPage > data.pages) {
                buildingPage = data.pages;
                params.set('page', String(buildingPage));
                data = await apiRequest(`/api/system/buildings?${params}`);
            }
            renderBuildings(data);
        } catch (error) {
            if (!buildingsById.size) {
                $tableBody.html(renderTemplate('admin-template-building-error'));
            }
            throw error;
        } finally {
            $tableBody.attr('aria-busy', 'false');
        }
    }

    function renderProfiles(data) {
        profilesById = new Map(data.items.map(item => [String(item.id), item]));
        const items = data.items.map(item => ({
            ...item,
            displayName: item.display_name || 'Anonymous',
            email: item.login_email || '—',
            stateRevision: item.game_state_revision ?? 0,
            roleMarkup: roleBadge(item.profile_role),
            statusMarkup: profileStatusBadge(item.profile_status),
            signInMethod: item.google_sub
                ? item.has_local_password ? 'Google + local' : 'Google'
                : item.has_local_password && item.login_email ? 'Email / local' : 'Guest',
            createdAt: formatAdminDate(item.created_at),
            updatedAt: formatAdminDate(item.updated_at),
            lastLoginAt: formatAdminDate(item.last_login_at),
            resetPasswordAction: adminProfile?.profile_role === 3
                && String(item.id) !== String(adminProfile.id)
                && item.has_local_password
                && item.login_email
                ? tableAction('reset-password', item.id, 'profile', 'bi-key')
                : '',
            deleteAction: adminProfile?.profile_role === 3
                ? tableAction('delete', item.id, 'profile', 'bi-trash3')
                : ''
        }));
        $('#playersTableBody')
            .html(renderTemplate('admin-template-profiles-table', { items }))
            .attr('aria-busy', 'false');
        profilePages = data.pages;
        const pageCount = data.total === 1 ? 'profile' : 'profiles';
        $('#playerPaginationInfo').text(`Page ${data.page} of ${data.pages} · ${data.total} ${pageCount}`);
        $('#playerPrevious').prop('disabled', data.page <= 1);
        $('#playerNext').prop('disabled', data.page >= data.pages);
    }

    async function loadProfiles() {
        const $tableBody = $('#playersTableBody');
        $tableBody.attr('aria-busy', 'true');
        try {
            const params = new URLSearchParams({
                page: String(profilePage),
                page_size: String(profilePageSize)
            });
            let data = await apiRequest(`/api/system/profiles?${params}`);
            if (profilePage > data.pages) {
                profilePage = data.pages;
                params.set('page', String(profilePage));
                data = await apiRequest(`/api/system/profiles?${params}`);
            }
            renderProfiles(data);
        } finally {
            $tableBody.attr('aria-busy', 'false');
        }
    }

    function setFormValue($form, name, value) {
        const $field = $form.find(`[name="${$.escapeSelector(name)}"]`);
        if (!$field.length) return;
        $field.val(typeof value === 'object' && value !== null ? JSON.stringify(value, null, 2) : value ?? '');
    }

    function setJsonFieldStatus(textarea, valid, message) {
        const $textarea = $(textarea);
        const $editor = $textarea.closest('[data-json-editor]');
        const $status = $editor.find('[data-json-status]');
        if (!$editor.length || !$status.length) {
            throw new Error('JSON editor status is missing from the form.');
        }
        if (valid) $textarea.removeAttr('aria-invalid');
        else $textarea.attr('aria-invalid', 'true');
        $status.attr('data-valid', String(valid)).text(message);
    }

    function parseJsonField(textarea, showDetails = false) {
        const source = textarea.value.trim();
        if (!source) {
            setJsonFieldStatus(textarea, false, 'JSON is required.');
            return undefined;
        }
        try {
            const value = JSON.parse(source);
            setJsonFieldStatus(textarea, true, 'Valid JSON');
            return value;
        } catch (error) {
            const detail = error instanceof Error ? error.message : 'Invalid JSON syntax.';
            setJsonFieldStatus(
                textarea,
                false,
                showDetails ? `Invalid JSON: ${detail}` : 'Invalid JSON',
            );
            return undefined;
        }
    }

    function refreshJsonFields($form) {
        $form.find('textarea[data-json-input]').each((_, textarea) => {
            parseJsonField(textarea);
        });
    }

    function formatJsonField(textarea) {
        const value = parseJsonField(textarea, true);
        if (value === undefined) {
            textarea.focus();
            return;
        }
        textarea.value = JSON.stringify(value, null, 2);
        setJsonFieldStatus(textarea, true, 'Formatted JSON');
        textarea.focus();
    }

    async function copyJsonField(textarea) {
        try {
            if (!navigator.clipboard?.writeText) {
                throw new Error('Clipboard access is unavailable in this browser.');
            }

            await navigator.clipboard.writeText(textarea.value);
            showToast(`${textarea.dataset.jsonLabel || 'JSON'} copied.`);
        } catch (error) {
            const detail = error instanceof Error ? error.message : 'Clipboard copy failed.';
            showToast(`Unable to copy JSON: ${detail}`);
        }
    }

    function absoluteMediaUrl(url, origin) {
        const value = String(url || '').trim();
        if (!value || /^https?:\/\//i.test(value)) return value;
        const base = String(origin || window.location.origin || '').replace(/\/+$/, '');
        return base ? `${base}/${value.replace(/^\/+/, '')}` : value;
    }

    function clearLessonMediaPreview() {
        if (lessonMediaPreviewObjectUrl) {
            URL.revokeObjectURL(lessonMediaPreviewObjectUrl);
            lessonMediaPreviewObjectUrl = null;
        }
        $('#lessonMediaThumbnail, #lessonMediaVideo').prop('hidden', true).removeAttr('src');
        $('#lessonMediaPreview').removeClass('hidden').prop('hidden', false);
        $('#lessonMediaPreviewMessage').text('No primary media selected');
    }

    function refreshLessonMediaPreview(cacheBust = false) {
        const file = $('#lessonPrimaryMediaFile').get(0)?.files?.[0];
        const url = $('#lessonPrimaryMediaUrl').val().trim();
        if (lessonMediaPreviewObjectUrl) {
            URL.revokeObjectURL(lessonMediaPreviewObjectUrl);
            lessonMediaPreviewObjectUrl = null;
        }
        if (!file && !url) {
            clearLessonMediaPreview();
            return;
        }

        let source = file
            ? (lessonMediaPreviewObjectUrl = URL.createObjectURL(file))
            : url;
        const isVideo = file
            ? file.type.startsWith('video/')
            : /\.(mp4|webm|ogv|ogg)(?:$|[?#])/i.test(url);
        if (cacheBust && !file && !isVideo) {
            const previewUrl = new URL(source, window.location.origin);
            previewUrl.searchParams.set('_media_preview', String(Date.now()));
            source = previewUrl.href;
        }
        $('#lessonMediaPreview').removeClass('hidden').prop('hidden', false);
        const $image = $('#lessonMediaThumbnail');
        const $video = $('#lessonMediaVideo');
        if (isVideo) {
            $image.prop('hidden', true).removeAttr('src');
            $video.prop('hidden', false).attr('src', source).get(0)?.load();
        } else {
            $video.prop('hidden', true).removeAttr('src');
            $image.prop('hidden', false).attr('src', source);
            $image.off('error').on('error', () => {
                $image.prop('hidden', true);
                $('#lessonMediaPreviewMessage').text('Preview unavailable');
            });
        }
        $('#lessonMediaPreviewMessage').text(file ? file.name : 'Current media');
    }

    function setLessonMediaUrl(url, origin) {
        const resolvedUrl = absoluteMediaUrl(url, origin);
        $('#lessonPrimaryMediaUrl')
            .val(resolvedUrl)
            .data('original-media-url', resolvedUrl)
            .data('media-origin', origin || '');
        refreshLessonMediaPreview();
    }

    function updateLessonMediaEditorState() {
        const hasLessonId = Boolean($('#lessonAdminForm [name="id"]').val());
        $('#lessonGenerateMedia').prop('disabled', !hasLessonId);
        if (!hasLessonId) {
            $('#lessonMediaGenerationStatus').text('Save the lesson before generating an illustration.');
        }
    }

    function editRecord(type, id) {
        const item = (type === 'lesson' ? lessonsById : buildingsById).get(String(id));
        if (!item) return;
        const $form = $(`#${type}AdminForm`);
        Object.entries(item).forEach(([key, value]) => setFormValue($form, key, value));
        if (type === 'building') {
            setFormValue($form, 'id', item.key);
            $('#buildingCreatedAt').text(item.created_at || '—');
            $('#buildingUpdatedAt').text(item.updated_at || '—');
        }
        if (type === 'lesson') {
            setLessonMediaUrl(item.primary_media_url, item.media_asset_origin);
            $('#lessonPrimaryMediaFile').val('');
            refreshLessonMediaPreview();
            updateLessonMediaEditorState();
            $('#lessonMediaGenerationStatus').text('Ready to generate an illustration from this lesson.');
        }
        refreshJsonFields($form);
        $(`#${type}ModalTitle`).text(`Edit ${type}`);
        openModal(`${type}Modal`);
    }

    function resetForm(type) {
        const $form = $(`#${type}AdminForm`);
        $form[0].reset();
        setFormValue($form, 'id', '');
        if (type === 'building') {
            $('#buildingCreatedAt').text('—');
            $('#buildingUpdatedAt').text('—');
        }
        if (type === 'lesson') {
            setLessonMediaUrl('', '');
            $('#lessonPrimaryMediaFile').val('');
            clearLessonMediaPreview();
            updateLessonMediaEditorState();
            $('#lessonMediaGenerationStatus').text('Save the lesson before generating an illustration.');
        }
        refreshJsonFields($form);
        pendingCopy = null;
        $(`#${type}ModalTitle`).text(type === 'lesson' ? 'Create lesson' : 'Add building');
        $(`#${type}SubmitLabel`).text(type === 'lesson' ? 'Save lesson' : 'Save building');
    }

    function lessonMediaState(form) {
        const urlField = $(form).find('[name="primary_media_url"]').get(0);
        const fileField = $(form).find('[name="primary_media_file"]').get(0);
        if (!urlField || !fileField) return null;
        const mediaUrl = urlField.value.trim();
        const mediaFile = fileField.files?.[0] || null;
        const originalMediaUrl = $(urlField).data('original-media-url') || '';
        return {
            mediaUrl,
            mediaFile,
            changed: Boolean(mediaFile) || mediaUrl !== originalMediaUrl
        };
    }

    async function updateLessonMedia(lessonId, media) {
        const body = new FormData();
        body.append('csrfToken', await refreshCsrf());
        body.append('media_url', media.mediaFile ? '' : media.mediaUrl);
        body.append('clear_media', String(!media.mediaFile && !media.mediaUrl));
        if (media.mediaFile) body.append('media_file', media.mediaFile);
        await apiRequest(`/api/system/lessons/${encodeURIComponent(lessonId)}/media`, {
            method: 'PUT',
            body
        });
    }

    async function generateLessonMedia() {
        const lessonId = $('#lessonAdminForm [name="id"]').val();
        if (!lessonId) {
            throw new Error('Save the lesson before generating an illustration.');
        }
        const result = await apiRequest(
            `/api/system/lessons/${encodeURIComponent(lessonId)}/media/generate`,
            {
                method: 'POST',
                body: JSON.stringify({ csrfToken: await refreshCsrf() })
            }
        );
        const mediaUrl = result.primary_media_url || '';
        setLessonMediaUrl(mediaUrl, result.media_asset_origin);
        $('#lessonPrimaryMediaFile').val('');
        refreshLessonMediaPreview(true);
        $('#lessonMediaGenerationStatus').text('AI illustration generated and saved.');
    }

    async function saveRecord(type, form) {
        if (type === 'profile') {
            const payload = Object.fromEntries($(form).serializeArray().map(({ name, value }) => [name, value]));
            payload.profile_role = Number(payload.profile_role);
            payload.csrfToken = await refreshCsrf();
            await apiRequest('/api/system/profiles', { method: 'POST', body: JSON.stringify(payload) });
            closeModal('#profileModal');
            showToast('Profile created.');
            profilePage = 1;
            await Promise.all([loadSummary(), loadProfiles()]);
            return;
        }
        const payload = Object.fromEntries($(form).serializeArray().map(({ name, value }) => [name, value]));
        const media = type === 'lesson' ? lessonMediaState(form) : null;
        const jsonFields = type === 'lesson'
            ? ['impact_scores', 'content_json', 'answer_key_json', 'metadata_json']
            : ['impact_scores', 'metadata_json', 'language_json', 'activity_log', 'history'];
        jsonFields.forEach(key => {
            const field = $(form).find(`[name="${$.escapeSelector(key)}"]`).get(0);
            if (!field) throw new Error(`The ${key} JSON editor is missing.`);
            const value = parseJsonField(field, true);
            if (value === undefined) {
                field.focus();
                throw new Error(`Fix the ${field.dataset.jsonLabel || key} JSON before saving.`);
            }
            payload[key] = value;
        });
        if (type === 'lesson') payload.unlock_category_id ||= null;
        payload.csrfToken = await refreshCsrf();
        const id = payload.id;
        delete payload.id;
        delete payload.primary_media_url;
        delete payload.primary_media_file;
        if (type === 'lesson' && adminProfile?.profile_role !== 3) {
            delete payload.primary_video_url;
        }
        const wasCopy = Boolean(pendingCopy);
        let savedRecord;
        if (wasCopy) {
            const copy = pendingCopy;
            const copyPayload = type === 'lesson'
                ? {
                    key: payload.key,
                    language_code: payload.language_code,
                    title: payload.title,
                    ...(adminProfile?.profile_role === 3
                        ? { primary_video_url: payload.primary_video_url || null }
                        : {}),
                    unlock_category_id: payload.unlock_category_id,
                    csrfToken: payload.csrfToken
                }
                : { key: payload.key, name: payload.name, purpose: payload.purpose, language_json: payload.language_json, activity_log: payload.activity_log, history: payload.history, csrfToken: payload.csrfToken };
            savedRecord = await apiRequest(`/api/system/${type}s/${encodeURIComponent(copy.id)}/copy`, {
                method: 'POST',
                body: JSON.stringify(copyPayload)
            });
            pendingCopy = null;
        } else {
            savedRecord = await apiRequest(`/api/system/${type}s${id ? `/${encodeURIComponent(id)}` : ''}`, {
                method: id ? 'PUT' : 'POST',
                body: JSON.stringify(payload)
            });
        }
        if (
            type === 'lesson'
            && adminProfile?.profile_role === 3
            && savedRecord?.id
            && media?.changed
        ) {
            await updateLessonMedia(savedRecord.id, media);
        }
        closeModal(`#${type}Modal`);
        showToast(`${type === 'lesson' ? 'Lesson' : 'Building'} ${wasCopy ? 'copied' : id ? 'saved' : 'created'}.`);
        await Promise.all([loadSummary(), type === 'lesson' ? loadLessons() : loadBuildings()]);
    }

    function copyRecord(type, id) {
        const item = (type === 'lesson' ? lessonsById : buildingsById).get(String(id));
        if (!item) return;
        pendingCopy = { type, id };
        const $form = $(`#${type}AdminForm`);
        Object.entries(item).forEach(([key, value]) => setFormValue($form, key, value));
        setFormValue($form, 'id', '');
        if (type === 'lesson') {
            setFormValue($form, 'key', `${item.key}-copy`);
            setFormValue($form, 'title', `${item.title} (Copy)`);
            setLessonMediaUrl('', '');
            $('#lessonPrimaryMediaFile').val('');
            clearLessonMediaPreview();
            updateLessonMediaEditorState();
        } else {
            setFormValue($form, 'key', `${item.key}-copy`);
            setFormValue($form, 'name', `${item.name} (Copy)`);
            $('#buildingCreatedAt').text('—');
            $('#buildingUpdatedAt').text('—');
        }
        $(`#${type}ModalTitle`).text(type === 'lesson' ? 'Copy lesson' : 'Copy building');
        $(`#${type}SubmitLabel`).text(type === 'lesson' ? 'Copy lesson' : 'Copy building');
        refreshJsonFields($form);
        openModal(`${type}Modal`);
    }

    async function deleteRecord(type, id) {
        await apiRequest(`/api/system/${type}s/${encodeURIComponent(id)}`, {
            method: 'DELETE',
            body: JSON.stringify({ csrfToken: await refreshCsrf() })
        });
        showToast(`${type === 'profile' ? 'Profile' : type} deleted.`);
        await loadWorkspace();
    }

    async function resetPlayerPassword(form) {
        if (!pendingPasswordReset) return;
        const values = Object.fromEntries($(form).serializeArray().map(({ name, value }) => [name, value]));
        if (values.password !== values.confirmPassword) {
            $('#resetPasswordError').text('Passwords do not match.').prop('hidden', false);
            $('#resetPasswordConfirm').trigger('focus');
            return;
        }
        const profileId = pendingPasswordReset.id;
        const body = JSON.stringify({
            password: values.password,
            confirmPassword: values.confirmPassword,
            csrfToken: await refreshCsrf()
        });
        $(form)[0].reset();
        await apiRequest(`/api/system/profiles/${encodeURIComponent(profileId)}/reset-password`, {
            method: 'POST',
            body
        });
        closeModal('#resetPasswordModal');
        showToast("Password reset. The player's active sessions were signed out.");
        await loadProfiles();
    }

    function openPasswordResetModal(id) {
        const profile = profilesById.get(String(id));
        if (
            !profile
            || !profile.has_local_password
            || !profile.login_email
            || String(profile.id) === String(adminProfile?.id)
        ) return;
        pendingPasswordReset = {
            id: profile.id,
            name: profile.display_name || profile.login_email || 'this player'
        };
        $('#resetPasswordForm')[0].reset();
        $('#resetPasswordError').text('').prop('hidden', true);
        $('#resetPasswordTarget').text(pendingPasswordReset.name);
        openModal('resetPasswordModal');
    }

    function openDeleteModal(type, id) {
        const records = type === 'lesson' ? lessonsById : type === 'building' ? buildingsById : profilesById;
        const record = records.get(String(id));
        pendingDeletion = { type, id };
        const label = type === 'lesson'
            ? record?.title || record?.key
            : type === 'building'
                ? record?.name || record?.key
                : record?.display_name || record?.login_email || 'this profile';
        $('#adminDeleteMessage').text(`You are about to permanently delete ${label || 'this record'}. This action cannot be undone.`);
        openModal('adminDeleteModal');
    }

    $(document).on('click', function (event) {
        const $target = $(event.target);
        const $jsonAction = $target.closest('[data-json-action]');
        if ($jsonAction.length) {
            const textarea = document.getElementById($jsonAction.attr('data-json-target'));
            if (!(textarea instanceof HTMLTextAreaElement)) {
                showToast('Unable to find the JSON field.');
                return;
            }
            if ($jsonAction.attr('data-json-action') === 'format') {
                formatJsonField(textarea);
            } else {
                void copyJsonField(textarea);
            }
            return;
        }
        const $retryBuildings = $target.closest('[data-retry-buildings]');
        if ($retryBuildings.length) {
            void loadBuildings().catch(error => showToast(error.message));
            return;
        }
        const $pageLink = $target.closest('[data-page-link]');
        if ($pageLink.length) {
            event.preventDefault();
            showPage($pageLink.attr('data-page-link'));
            return;
        }
        const $openButton = $target.closest('[data-open-modal]');
        if ($openButton.length) {
            const id = $openButton.attr('data-open-modal');
            if (id === 'lessonModal') resetForm('lesson');
            if (id === 'buildingModal') resetForm('building');
            if (id === 'profileModal') {
                $('#profileAdminForm')[0].reset();
                $('#profileModalTitle').text('Add profile');
            }
            openModal(id);
            return;
        }
        const $closeButton = $target.closest('[data-close-modal]');
        if ($closeButton.length) {
            closeModal($closeButton.closest('.modal-backdrop'));
            return;
        }
        if ($target.hasClass('modal-backdrop')) closeModal($target);

        const $editButton = $target.closest('[data-admin-edit]');
        if ($editButton.length) {
            editRecord($editButton.attr('data-admin-edit'), $editButton.attr('data-id'));
            return;
        }
        const $copyButton = $target.closest('[data-admin-copy]');
        if ($copyButton.length) {
            copyRecord($copyButton.attr('data-admin-copy'), $copyButton.attr('data-id'));
            return;
        }
        const $resetPasswordButton = $target.closest('[data-admin-reset-password]');
        if ($resetPasswordButton.length) {
            openPasswordResetModal($resetPasswordButton.attr('data-id'));
            return;
        }
        const $deleteButton = $target.closest('[data-admin-delete]');
        if ($deleteButton.length) {
            openDeleteModal($deleteButton.attr('data-admin-delete'), $deleteButton.attr('data-id'));
            return;
        }
        const $playerButton = $target.closest('[data-open-player]');
        if ($playerButton.length) {
            void apiRequest(`/api/system/profiles/${$playerButton.attr('data-open-player')}`)
                .then(data => { setPlayerDetail(data); openModal('playerModal'); })
                .catch(error => showToast(error.message));
        }
    });

    $('#mobileMenuButton').on('click', () => {
        sidebar.addClass('is-open');
        scrim.addClass('is-open');
        mobileMenuButton.attr('aria-expanded', 'true');
        scrim.attr('aria-hidden', 'false');
        document.body.classList.add('admin-mobile-menu-open');
        sidebar.find('[data-page-link]').filter(':visible').first().trigger('focus');
    });
    scrim.on('click', closeMobileMenu);
    $(document).on('keydown', event => {
        if (event.key === 'Escape') {
            $('.modal-backdrop.is-open').not('#adminLoginModal').each(function () { closeModal(this); });
            closeMobileMenu();
        }
        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
            event.preventDefault();
            $('#globalSearch').trigger('focus');
        }
    });
    $('#globalSearch').on('input', () => {
        toggleSearchClear();
        const page = $('.page-view:not([hidden])').attr('data-page');
        if (page === 'lessons') {
            lessonPage = 1;
            void loadLessons().catch(error => showToast(error.message));
        } else if (page === 'buildings') {
            buildingPage = 1;
            void loadBuildings().catch(error => showToast(error.message));
        }
    });
    $('#globalSearchClear').on('click', () => {
        $('#globalSearch').val('').trigger('input').trigger('focus');
    });
    $('#lessonStatusFilter, #lessonDifficultyFilter, #lessonLanguageFilter').on('change', () => {
        lessonPage = 1;
        void loadLessons().catch(error => showToast(error.message));
    });
    $('#buildingLanguageFilter, #buildingCategoryPurposeCodeFilter, #buildingCreatorFilter').on('input change', () => {
        buildingPage = 1;
        void loadBuildings().catch(error => showToast(error.message));
    });
    $('#buildingClearFilters').on('click', () => {
        buildingPage = 1;
        $('#buildingLanguageFilter').val('');
        $('#buildingCategoryPurposeCodeFilter').val('');
        $('#buildingCreatorFilter').val('');
        $('#globalSearch').val('');
        toggleSearchClear();
        void loadBuildings().catch(error => showToast(error.message));
    });
    $('#lessonPrevious').on('click', () => {
        if (lessonPage > 1) {
            lessonPage -= 1;
            void loadLessons().catch(error => showToast(error.message));
        }
    });
    $('#lessonNext').on('click', () => {
        if (lessonPage < lessonPages) {
            lessonPage += 1;
            void loadLessons().catch(error => showToast(error.message));
        }
    });
    $('#buildingPrevious').on('click', () => {
        if (buildingPage > 1) {
            buildingPage -= 1;
            void loadBuildings().catch(error => showToast(error.message));
        }
    });
    $('#buildingNext').on('click', () => {
        if (buildingPage < buildingPages) {
            buildingPage += 1;
            void loadBuildings().catch(error => showToast(error.message));
        }
    });
    $('#playerPrevious').on('click', () => {
        if (profilePage > 1) {
            profilePage -= 1;
            void loadProfiles().catch(error => showToast(error.message));
        }
    });
    $('#playerNext').on('click', () => {
        if (profilePage < profilePages) {
            profilePage += 1;
            void loadProfiles().catch(error => showToast(error.message));
        }
    });
    $('#adminLoginForm').on('submit', event => {
        event.preventDefault();
        void signIn($('#adminLoginEmail').val().trim(), $('#adminLoginPassword').val()).then(() => {
            $('#adminLoginPassword').val('');
        });
    });
    $('#adminDeleteConfirm').on('click', function () {
        if (!pendingDeletion) return;
        const { type, id } = pendingDeletion;
        const $button = $(this);
        $button.prop('disabled', true);
        void deleteRecord(type, id)
            .then(() => {
                closeModal('#adminDeleteModal');
                pendingDeletion = null;
            })
            .catch(error => showToast(`Unable to delete: ${error.message}`))
            .finally(() => $button.prop('disabled', false));
    });
    $('textarea[data-json-input]')
        .on('input', function () { parseJsonField(this); })
        .on('blur', function () { parseJsonField(this, true); });
    $('form[data-admin-form]').on('submit', function (event) {
        event.preventDefault();
        void saveRecord($(this).attr('data-admin-form'), this)
            .catch(error => showToast(`Unable to save: ${error.message}`));
    });
    $('#resetPasswordForm').on('submit', function (event) {
        event.preventDefault();
        const $button = $('#resetPasswordSubmit');
        $button.prop('disabled', true);
        void resetPlayerPassword(this)
            .catch(error => showToast(`Unable to reset password: ${error.message}`))
            .finally(() => $button.prop('disabled', false));
    });
    $('#resetPasswordForm input').on('input', () => {
        $('#resetPasswordError').text('').prop('hidden', true);
    });
    $('#lessonPrimaryMediaUrl').on('input', refreshLessonMediaPreview);
    $('#lessonPrimaryMediaFile').on('change', refreshLessonMediaPreview);
    $('#lessonGenerateMedia').on('click', function () {
        const $button = $(this);
        $button.prop('disabled', true);
        $button.attr('aria-busy', 'true').addClass('is-generating');
        $button.find('i').removeClass('bi-stars').addClass('bi-arrow-repeat');
        $('#lessonMediaGenerationStatus').text('Generating illustration…');
        void generateLessonMedia()
            .then(() => showToast('AI lesson illustration generated.'))
            .catch(error => {
                $('#lessonMediaGenerationStatus').text('Generation failed.');
                showToast(`Unable to generate media: ${error.message}`);
            })
            .finally(() => {
                $button.removeAttr('aria-busy').removeClass('is-generating');
                $button.find('i').removeClass('bi-arrow-repeat').addClass('bi-stars');
                $button.prop(
                    'disabled',
                    !$('#lessonAdminForm [name="id"]').val()
                );
            });
    });

    $('#currentYear').text(new Date().getFullYear());
    const initialPage = window.location.hash.replace('#', '');
    showPage(pageMeta[initialPage] ? initialPage : 'overview');
    adminProfile = null;
    setRoleVisibility();
    openModal('adminLoginModal');
    void apiRequest('/api/profile').then(profile => {
        if ([2, 3].includes(profile.profile_role)) {
            adminProfile = profile;
            $('#adminLoginModal').removeClass('is-open');
            $('body').removeClass('overflow-hidden');
            $('#adminUserName').text(profile.name || profile.email || 'Administrator');
            $('#adminUserEmail').text(profile.email || profile.local_email || 'Admin account');
            setAdminProfileDetails(profile);
            setRoleVisibility();
            return loadWorkspace();
        }
        return undefined;
    }).catch(() => undefined);

    window.EudapolisAdminUI = {
        showPage,
        openModal,
        closeModal,
        showToast,
        setMetric(id, value) { $(`#${$.escapeSelector(id)}`).text(value ?? '—'); },
        setAdminIdentity(name, email) {
            if (name) $('#adminUserName').text(name);
            if (email) $('#adminUserEmail').text(email);
        }
    };
})();
