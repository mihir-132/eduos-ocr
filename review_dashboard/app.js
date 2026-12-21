"use strict";

/* ==================================================
   EduOS Review Dashboard
   Functional frontend implementation
   ================================================== */


/* --------------------------------------------------
   Supported data categories
   -------------------------------------------------- */

const CATEGORY_LABELS = Object.freeze({
    drafts: "Generated Questions",
    historical_drafts: "Historical Questions",
    pages: "Extracted Pages",
    issues: "Reported Issues",
    summary: "Run Summary",
    run_metadata: "Run Metadata",
    question_comparison: "Question Comparison",
    filtered_questions: "Filtered Questions",
    retained_questions: "Retained Questions",
    manual_review: "Manual Review",
    completed_manual_review: "Completed Manual Review",
    scientific_review: "Scientific Review",
    correction_sessions: "Correction Sessions",
    correction_proposals: "Correction Proposals",
    correction_quality: "Correction Quality",
    correction_summary: "Correction Summary",
    application_apply: "Correction Application - Apply",
    application_propose: "Correction Application - Propose",
    application_verified: "Correction Application - Verified",
    application_comparison: "Application Comparison",
    application_corrections: "Application Corrections",
    application_quality: "Application Quality",
    application_summary: "Application Summary",
    synthetic_approval_tests: "Synthetic Approval Tests"
});


const CATEGORY_DESCRIPTIONS = Object.freeze({
    drafts:
        "Current generated questions and answers.",

    historical_drafts:
        "Historical questions kept separate from current drafts.",

    pages:
        "Extracted source text and page-level OCR information.",

    issues:
        "Reported extraction and generation issues.",

    summary:
        "Stored run summary. Historical counts may differ from current records.",

    run_metadata:
        "Recorded execution environment and OCR configuration.",

    question_comparison:
        "Comparison between historical and current generated questions.",

    filtered_questions:
        "Questions removed or modified during generation.",

    retained_questions:
        "Questions retained after generation changes.",

    manual_review:
        "Original manual review records.",

    completed_manual_review:
        "Completed manual review records.",

    scientific_review:
        "Detected scientific notation findings requiring review.",

    correction_sessions:
        "Original and corrected content with correction history.",

    correction_proposals:
        "Individual proposed corrections.",

    correction_quality:
        "Quality measurements before and after proposed corrections.",

    correction_summary:
        "Stored correction benchmark summary.",

    application_apply:
        "Records produced in apply mode.",

    application_propose:
        "Proposed corrections without application.",

    application_verified:
        "Records produced in verified mode. Mode alone does not imply source verification.",

    application_comparison:
        "Comparison of original, proposed and actual content.",

    application_corrections:
        "Individual correction application records.",

    application_quality:
        "Quality measurements for correction application.",

    application_summary:
        "Stored correction application summary.",

    synthetic_approval_tests:
        "Simulated approval tests, not genuine source verification."
});


const APPLICATION_CATEGORIES = Object.freeze({
    apply: "application_apply",
    propose: "application_propose",
    verified: "application_verified"
});


const LANGUAGE_LABELS = Object.freeze({
    eng: "English",
    hin: "Hindi",
    guj: "Gujarati",
    unknown: "Unknown"
});


/* --------------------------------------------------
   Dashboard state
   -------------------------------------------------- */

const state = {
    datasets: [],
    datasetId: null,
    dataset: null,
    statistics: null,
    category: null,
    requestVersion: 0
};


/* --------------------------------------------------
   DOM helpers
   -------------------------------------------------- */

function element(id) {
    const node = document.getElementById(id);

    if (!node) {
        throw new Error(
            `Required dashboard element missing: ${id}`
        );
    }

    return node;
}


function setText(id, value) {
    element(id).textContent = String(value);
}


function setHidden(id, hidden) {
    element(id).hidden = Boolean(hidden);
}


function clearElement(id) {
    element(id).replaceChildren();
}


function createNode(tag, text, className) {
    const node = document.createElement(tag);

    if (text !== undefined && text !== null) {
        node.textContent = String(text);
    }

    if (className) {
        node.className = className;
    }

    return node;
}


function createOption(value, label) {
    const option = document.createElement("option");

    option.value = value;
    option.textContent = label;

    return option;
}


function hasOwn(object, key) {
    return Object.prototype.hasOwnProperty.call(
        object,
        key
    );
}


/* --------------------------------------------------
   Display formatting
   -------------------------------------------------- */

function categoryLabel(category) {
    return hasOwn(CATEGORY_LABELS, category)
        ? CATEGORY_LABELS[category]
        : humanize(category);
}


function humanize(value) {
    return String(value)
        .replace(/_/g, " ")
        .replace(/\b\w/g, character =>
            character.toUpperCase()
        );
}


function formatNumber(value) {
    if (value === null || value === undefined) {
        return "N/A";
    }

    if (typeof value !== "number") {
        return String(value);
    }

    return new Intl.NumberFormat("en-IN", {
        maximumFractionDigits: 2
    }).format(value);
}


function formatBytes(value) {
    if (
        typeof value !== "number" ||
        !Number.isFinite(value) ||
        value < 0
    ) {
        return "N/A";
    }

    if (value < 1024) {
        return `${value} B`;
    }

    const units = ["KB", "MB", "GB", "TB"];

    let size = value / 1024;
    let unit = 0;

    while (
        size >= 1024 &&
        unit < units.length - 1
    ) {
        size /= 1024;
        unit += 1;
    }

    return `${size.toFixed(2)} ${units[unit]}`;
}


function formatPercentage(value) {
    if (value === null || value === undefined) {
        return "N/A";
    }

    return `${formatNumber(value)}%`;
}


function formatLanguage(value) {
    if (hasOwn(LANGUAGE_LABELS, value)) {
        return LANGUAGE_LABELS[value];
    }

    return String(value);
}


function formatValue(value, field = "") {
    if (value === null || value === undefined) {
        return "N/A";
    }

    if (
        field === "language" ||
        field === "question_language"
    ) {
        return formatLanguage(value);
    }

    if (typeof value === "boolean") {
        return value ? "Yes" : "No";
    }

    if (typeof value === "number") {
        return String(value);
    }

    if (typeof value === "string") {
        return value === "" ? "(empty)" : value;
    }

    if (Array.isArray(value)) {
        if (value.length === 0) {
            return "(none)";
        }

        if (
            value.every(item =>
                typeof item === "string"
            )
        ) {
            return value.join("; ");
        }

        return JSON.stringify(value, null, 2);
    }

    if (typeof value === "object") {
        return JSON.stringify(value, null, 2);
    }

    return String(value);
}


/* --------------------------------------------------
   HTTP API communication
   -------------------------------------------------- */

async function fetchJSON(path) {
    const response = await fetch(path, {
        method: "GET",
        cache: "no-store",
        headers: {
            Accept: "application/json"
        }
    });

    let payload;

    try {
        payload = await response.json();

    } catch (error) {
        throw new Error(
            `Invalid JSON response from ${path}`
        );
    }

    if (!response.ok) {
        const message =
            payload &&
            typeof payload.error === "string"
                ? payload.error
                : `HTTP error ${response.status}`;

        throw new Error(message);
    }

    return payload;
}


function datasetQuery(datasetId) {
    return `?id=${encodeURIComponent(datasetId)}`;
}


async function checkServerHealth() {
    const status = element("server-status");

    try {
        const response = await fetchJSON(
            "/api/health"
        );

        if (response.status !== "ok") {
            throw new Error(
                "Unexpected server health response."
            );
        }

        status.className = "connected";

        status.textContent =
            "Server connected";

        return true;

    } catch (error) {
        status.className = "disconnected";

        status.textContent =
            "Server connection unavailable";

        throw error;
    }
}


/* --------------------------------------------------
   Loading and error states
   -------------------------------------------------- */

function showError(message) {
    setText("error-message", message);
    setHidden("error-message", false);
}


function clearError() {
    setText("error-message", "");
    setHidden("error-message", true);
}


function setLoading(loading, message) {
    if (message) {
        setText("loading-message", message);
    }

    setHidden("loading-message", !loading);

    element("refresh-button").disabled = loading;

    element("dataset-select").disabled =
        loading || state.datasets.length === 0;

    element("category-select").disabled =
        loading ||
        !state.dataset ||
        Object.keys(state.dataset.data).length === 0;

    element("application-mode-select").disabled =
        loading;
}


function clearRecordView() {

    recordViewState.records = [];
    recordViewState.filteredRecords = [];
    recordViewState.searchIndex = [];
    recordViewState.page = 1;
    clearElement("record-table-head");
    clearElement("record-table-body");

    setText("category-title", "");
    setText("category-description", "");
    setText("record-count", "");
    setText("document-content", "");

    setHidden("record-table-container", true);
    setHidden("document-container", true);
    setHidden("empty-records-message", true);
    setHidden("application-mode-section", true);
    setHidden("filter-controls", true);
    setHidden("pagination-controls", true);
}


function clearDatasetView() {
    state.dataset = null;
    state.statistics = null;
    state.category = null;

    setHidden("dataset-content", true);
    setHidden("dataset-errors", true);

    clearElement("dataset-error-list");
    clearElement("statistics-content");
    clearElement("available-categories");

    setText("dataset-path", "");

    const categorySelect = element(
        "category-select"
    );

    categorySelect.replaceChildren(
        createOption("", "Select a category")
    );

    categorySelect.disabled = true;

    clearRecordView();
}


function showNoDataset(message) {
    clearDatasetView();

    setText("no-dataset-message", message);

    setHidden("no-dataset-section", false);
}


function renderDatasetErrors(errors) {
    const container = element(
        "dataset-error-list"
    );

    container.replaceChildren();

    if (!Array.isArray(errors) || !errors.length) {
        setHidden("dataset-errors", true);
        return;
    }

    for (const error of errors) {
        const block = createNode("div");

        const heading = createNode(
            "strong",
            error.filename ||
            categoryLabel(
                error.category || "unknown"
            )
        );

        block.appendChild(heading);

        if (error.relative_path) {
            block.appendChild(
                createNode(
                    "div",
                    error.relative_path
                )
            );
        }

        block.appendChild(
            createNode(
                "div",
                error.error || "Unknown loading error."
            )
        );

        container.appendChild(block);
    }

    setHidden("dataset-errors", false);
}


/* --------------------------------------------------
   Dataset inventory
   -------------------------------------------------- */

function renderDatasetOptions() {
    const select = element("dataset-select");

    select.replaceChildren(
        createOption("", "Select a dataset")
    );

    for (const dataset of state.datasets) {
        const label =
            `${dataset.dataset_id} ` +
            `(${dataset.file_count} files)`;

        select.appendChild(
            createOption(
                dataset.dataset_id,
                label
            )
        );
    }

    setText(
        "dataset-count",
        `${state.datasets.length} datasets available`
    );

    select.disabled =
        state.datasets.length === 0;
}


async function loadDatasetInventory() {
    const response = await fetchJSON(
        "/api/datasets"
    );

    if (
        !response ||
        !Array.isArray(response.datasets)
    ) {
        throw new Error(
            "Invalid dataset inventory response."
        );
    }

    state.datasets = response.datasets;

    renderDatasetOptions();

    return state.datasets;
}


/* --------------------------------------------------
   Dataset overview
   -------------------------------------------------- */

function renderOverview() {
    const statistics = state.statistics;

    const overview = statistics.overview || {};

    const drafts = statistics.drafts;

    setText(
        "dataset-name",
        statistics.name || state.datasetId
    );

    setText(
        "dataset-path",
        `Dataset: ${state.datasetId}`
    );

    setText(
        "metric-file-count",
        formatNumber(overview.file_count)
    );

    setText(
        "metric-loaded-files",
        formatNumber(overview.loaded_files)
    );

    setText(
        "metric-size",
        formatBytes(overview.size_bytes)
    );

    setText(
        "metric-errors",
        formatNumber(overview.error_count)
    );

    setText(
        "metric-drafts",
        formatNumber(drafts?.total)
    );

    setText(
        "metric-flagged",
        formatNumber(drafts?.flagged)
    );

    setText(
        "metric-unflagged",
        formatNumber(drafts?.unflagged)
    );

    setText(
        "metric-flagged-percent",
        formatPercentage(drafts?.flagged_percent)
    );

    setText(
        "metric-pages",
        formatNumber(statistics.pages?.total)
    );

    setText(
        "metric-issues",
        formatNumber(statistics.issues?.total)
    );

    setText(
        "metric-corrections",
        formatNumber(
            statistics.corrections?.total_proposals
        )
    );

    setText(
        "metric-scientific",
        formatNumber(
            statistics.scientific_review?.total_findings
        )
    );

    const categories = element(
        "available-categories"
    );

    categories.replaceChildren();

    const available =
        overview.available_categories || [];

    for (const category of available) {
        categories.appendChild(
            createNode(
                "li",
                categoryLabel(category)
            )
        );
    }

    if (available.length === 0) {
        categories.appendChild(
            createNode(
                "li",
                "No loaded data categories"
            )
        );
    }
}


/* --------------------------------------------------
   Dataset statistics
   -------------------------------------------------- */

function appendStatisticsTable(
    container,
    title,
    values,
    field
) {
    const heading = createNode("h4", title);

    container.appendChild(heading);

    const entries = Object.entries(values);

    if (entries.length === 0) {
        container.appendChild(
            createNode("p", "No entries")
        );

        return;
    }

    const wrapper = createNode(
        "div",
        null,
        "table-container"
    );

    const table = createNode("table");
    const head = createNode("thead");
    const headRow = createNode("tr");

    headRow.appendChild(
        createNode("th", "Category")
    );

    headRow.appendChild(
        createNode("th", "Value")
    );

    head.appendChild(headRow);

    table.appendChild(head);

    const body = createNode("tbody");

    for (const [key, value] of entries) {
        const row = createNode("tr");

        const label =
            field === "by_language"
                ? formatLanguage(key)
                : key;

        row.appendChild(
            createNode("td", label)
        );

        row.appendChild(
            createNode(
                "td",
                formatValue(value)
            )
        );

        body.appendChild(row);
    }

    table.appendChild(body);

    wrapper.appendChild(table);

    container.appendChild(wrapper);
}


function renderStatisticsGroup(
    title,
    values,
    parent
) {
    if (
        values === null ||
        values === undefined
    ) {
        return;
    }

    const group = createNode(
        "div",
        null,
        "statistics-group"
    );

    group.appendChild(
        createNode("h3", title)
    );

    const scalarList = createNode("dl");

    for (const [key, value] of Object.entries(values)) {
        if (
            value !== null &&
            typeof value === "object"
        ) {
            continue;
        }

        scalarList.appendChild(
            createNode("dt", humanize(key))
        );

        const display =
            key.endsWith("_percent")
                ? formatPercentage(value)
                : formatValue(value);

        scalarList.appendChild(
            createNode("dd", display)
        );
    }

    if (scalarList.children.length > 0) {
        group.appendChild(scalarList);
    }

    for (const [key, value] of Object.entries(values)) {
        if (
            value === null ||
            typeof value !== "object"
        ) {
            continue;
        }

        if (Array.isArray(value)) {
            group.appendChild(
                createNode("h4", humanize(key))
            );

            group.appendChild(
                createNode(
                    "p",
                    formatValue(value)
                )
            );

            continue;
        }

        appendStatisticsTable(
            group,
            humanize(key),
            value,
            key
        );
    }

    parent.appendChild(group);
}


function renderStatistics() {
    const container = element(
        "statistics-content"
    );

    container.replaceChildren();

    const statistics = state.statistics;

    const groups = [
        ["Current Questions", statistics.drafts],

        [
            "Historical Questions",
            statistics.historical_drafts
        ],

        ["Extracted Pages", statistics.pages],

        ["Reported Issues", statistics.issues],

        [
            "Correction Sessions",
            statistics.corrections
        ],

        [
            "Manual Review",
            statistics.manual_review
        ],

        [
            "Completed Manual Review",
            statistics.completed_manual_review
        ],

        [
            "Scientific Review",
            statistics.scientific_review
        ]
    ];

    for (const [title, values] of groups) {
        renderStatisticsGroup(
            title,
            values,
            container
        );
    }

    const applications =
        statistics.applications || {};

    for (const [mode, values] of Object.entries(applications)) {
        renderStatisticsGroup(
            `Correction Application - ${humanize(mode)}`,
            values,
            container
        );
    }

    if (container.children.length === 0) {
        container.appendChild(
            createNode(
                "p",
                "No record statistics available."
            )
        );
    }
}


/* --------------------------------------------------
   Record category selection
   -------------------------------------------------- */

function renderCategoryOptions(
    preferredCategory = null
) {
    const select = element(
        "category-select"
    );

    select.replaceChildren();

    const categories = Object.keys(
        state.dataset.data
    );

    if (categories.length === 0) {
        select.appendChild(
            createOption(
                "",
                "No available categories"
            )
        );

        select.disabled = true;

        clearRecordView();

        setText(
            "empty-records-message",
            "No data categories could be loaded."
        );

        setHidden(
            "empty-records-message",
            false
        );

        return;
    }

    const ordered = [
        ...Object.keys(CATEGORY_LABELS).filter(
            category => categories.includes(category)
        ),

        ...categories.filter(
            category =>
                !hasOwn(CATEGORY_LABELS, category)
        ).sort()
    ];

    for (const category of ordered) {
        const value =
            state.dataset.data[category];

        const count = Array.isArray(value)
            ? ` (${value.length})`
            : " (document)";

        select.appendChild(
            createOption(
                category,
                categoryLabel(category) + count
            )
        );
    }

    select.disabled = false;

    const selected =
        ordered.includes(preferredCategory)
            ? preferredCategory
            : ordered.includes("drafts")
                ? "drafts"
                : ordered[0];

    select.value = selected;

    selectCategory(selected);
}


/* --------------------------------------------------
   Correction application mode selection
   -------------------------------------------------- */

function renderApplicationModes(category) {
    const modes = Object.entries(
        APPLICATION_CATEGORIES
    );

    const current = modes.find(
        ([mode, value]) => value === category
    );

    if (!current) {
        setHidden(
            "application-mode-section",
            true
        );

        return;
    }

    const select = element(
        "application-mode-select"
    );

    select.replaceChildren();

    for (const [mode, value] of modes) {
        const option = createOption(
            mode,
            humanize(mode)
        );

        option.disabled = !hasOwn(
            state.dataset.data,
            value
        );

        select.appendChild(option);
    }

    select.value = current[0];

    setHidden(
        "application-mode-section",
        false
    );
}


/* --------------------------------------------------
   Record table rendering
   -------------------------------------------------- */

const PREFERRED_COLUMNS = [
    "draft_id",
    "review_id",
    "question",
    "answer",
    "original_question",
    "original_answer",
    "corrected_question",
    "corrected_answer",
    "old_question",
    "old_answer",
    "new_question",
    "new_answer",
    "text",
    "question_language",
    "language",
    "question_type",
    "status",
    "reuse_status",
    "flags",
    "application_mode",
    "application_status",
    "review_status",
    "manual_review_status",
    "source_verified",
    "validation_status",
    "issue_type",
    "severity",
    "stage",
    "details",
    "source_filename",
    "page_number"
];


function getRecordColumns(records) {
    const fields = new Set();

    for (const record of records) {
        for (const field of Object.keys(record)) {
            fields.add(field);
        }
    }

    const preferred = PREFERRED_COLUMNS.filter(
        field => fields.has(field)
    );

    const remaining = [...fields].filter(
        field => !preferred.includes(field)
    );

    return [...preferred, ...remaining];
}


function renderRecordTable(records) {
    const head = element("record-table-head");

    const body = element("record-table-body");

    head.replaceChildren();
    body.replaceChildren();

    if (records.length === 0) {
        setHidden(
            "record-table-container",
            true
        );

        setText(
            "empty-records-message",
            "No records available."
        );

        setHidden(
            "empty-records-message",
            false
        );

        return;
    }

    const columns = getRecordColumns(records);

    const headerRow = createNode("tr");

    for (const field of columns) {
        const cell = createNode(
            "th",
            humanize(field)
        );

        cell.scope = "col";

        headerRow.appendChild(cell);
    }

    head.appendChild(headerRow);

    const fragment =
        document.createDocumentFragment();

    for (const record of records) {
        const row = createNode("tr");

        for (const field of columns) {
            const cell = createNode(
                "td",
                formatValue(
                    hasOwn(record, field)
                        ? record[field]
                        : undefined,
                    field
                )
            );

            row.appendChild(cell);
        }

        fragment.appendChild(row);
    }

    body.appendChild(fragment);

    setText(
        "record-table-caption",
        categoryLabel(state.category)
    );

    setHidden(
        "empty-records-message",
        true
    );

    setHidden(
        "record-table-container",
        false
    );
}


/* --------------------------------------------------
   JSON document rendering
   -------------------------------------------------- */

function renderDocument(value) {
    setText(
        "document-content",
        JSON.stringify(value, null, 2)
    );

    setText(
        "record-count",
        "1 document"
    );

    setHidden(
        "document-container",
        false
    );
}


/* --------------------------------------------------
   Selected category rendering
   -------------------------------------------------- */

function selectCategory(category) {
    clearRecordView();

    state.category = null;

    if (
        !state.dataset ||
        !hasOwn(state.dataset.data, category)
    ) {
        return;
    }

    state.category = category;

    element("category-select").value =
        category;

    setText(
        "category-title",
        categoryLabel(category)
    );

    setText(
        "category-description",
        hasOwn(CATEGORY_DESCRIPTIONS, category)
            ? CATEGORY_DESCRIPTIONS[category]
            : "Loaded dataset content."
    );

    renderApplicationModes(category);

    const value = state.dataset.data[category];

    if (Array.isArray(value)) {
        initializeRecordControls(value);
    } else {
        renderDocument(value);
    }
}


/* --------------------------------------------------
   Selected dataset loading
   -------------------------------------------------- */

async function loadSelectedDataset(
    datasetId,
    preferredCategory = null
) {
    const version = ++state.requestVersion;

    clearError();

    clearDatasetView();

    state.datasetId = datasetId;

    if (!datasetId) {
        showNoDataset(
            "Select an available dataset to begin reviewing."
        );

        setLoading(false);

        return;
    }

    setHidden("no-dataset-section", true);

    setLoading(
        true,
        `Loading dataset: ${datasetId}`
    );

    try {
        const query = datasetQuery(datasetId);

        const [dataset, statistics] =
            await Promise.all([
                fetchJSON("/api/dataset" + query),

                fetchJSON("/api/statistics" + query)
            ]);

        if (version !== state.requestVersion) {
            return;
        }

        if (
            !dataset ||
            !dataset.data ||
            typeof dataset.data !== "object" ||
            Array.isArray(dataset.data) ||
            !Array.isArray(dataset.errors) ||
            dataset.dataset_id !== datasetId
        ) {
            throw new Error(
                "Invalid dataset response."
            );
        }

        if (
            !statistics ||
            !statistics.overview ||
            statistics.dataset_id !== datasetId
        ) {
            throw new Error(
                "Invalid statistics response."
            );
        }

        state.dataset = dataset;

        state.statistics = statistics;

        renderDatasetErrors(dataset.errors);

        renderOverview();

        renderStatistics();

        renderCategoryOptions(
            preferredCategory
        );

        setHidden("dataset-content", false);

    } catch (error) {
        if (version !== state.requestVersion) {
            return;
        }

        clearDatasetView();

        showError(
            `Unable to load dataset: ${error.message}`
        );

        showNoDataset(
            "The selected dataset could not be loaded."
        );

    } finally {
        if (version === state.requestVersion) {
            setLoading(false);
        }
    }
}


/* --------------------------------------------------
   Dashboard refresh
   -------------------------------------------------- */

async function refreshDashboard() {
    const version = ++state.requestVersion;

    const previousDataset = state.datasetId;

    const previousCategory = state.category;

    clearError();

    clearDatasetView();

    setHidden("no-dataset-section", true);

    setLoading(
        true,
        "Discovering available datasets..."
    );

    try {
        await checkServerHealth();

        await loadDatasetInventory();

        if (version !== state.requestVersion) {
            return;
        }

        if (state.datasets.length === 0) {
            state.datasetId = null;

            showNoDataset(
                "No supported benchmark datasets were found."
            );

            return;
        }

        const previousAvailable =
            state.datasets.some(
                dataset =>
                    dataset.dataset_id === previousDataset
            );

        const selected = previousAvailable
            ? previousDataset
            : state.datasets[0].dataset_id;

        element("dataset-select").value =
            selected;

        await loadSelectedDataset(
            selected,
            previousAvailable
                ? previousCategory
                : null
        );

    } catch (error) {
        if (version !== state.requestVersion) {
            return;
        }

        state.datasets = [];

        state.datasetId = null;

        renderDatasetOptions();

        showError(
            `Dashboard connection failed: ${error.message}`
        );

        showNoDataset(
            "Unable to discover benchmark datasets."
        );

    } finally {
        if (version === state.requestVersion) {
            setLoading(false);
        }
    }
}


/* --------------------------------------------------
   Event registration
   -------------------------------------------------- */

function registerEvents() {
    element("refresh-button").addEventListener(
        "click",
        refreshDashboard
    );

    element("dataset-select").addEventListener(
        "change",
        event => {
            loadSelectedDataset(
                event.target.value
            );
        }
    );

    element("category-select").addEventListener(
        "change",
        event => {
            selectCategory(
                event.target.value
            );
        }
    );

    element(
        "application-mode-select"
    ).addEventListener(
        "change",
        event => {
            const category =
                APPLICATION_CATEGORIES[
                    event.target.value
                ];

            if (category) {
                selectCategory(category);
            }
        }
    );
}


/* --------------------------------------------------
   Dashboard initialization
   -------------------------------------------------- */

async function initializeDashboard() {
    registerEvents();

    registerRecordControlEvents();

    await refreshDashboard();
}


document.addEventListener(
    "DOMContentLoaded",
    () => {
        initializeDashboard().catch(error => {
            console.error(
                "Dashboard initialization failed:",
                error
            );

            showError(
                `Dashboard initialization failed: ${error.message}`
            );

            setLoading(false);
        });
    }
);


/* --------------------------------------------------
   Record search, filtering and pagination
   -------------------------------------------------- */

const recordViewState = {
    records: [],
    filteredRecords: [],
    searchIndex: [],
    page: 1,
    pageSize: 25
};


const RECORD_FILTERS = [
    {
        id: "language-filter",
        label: "All languages",
        fields: [
            "question_language",
            "language"
        ]
    },
    {
        id: "type-filter",
        label: "All question types",
        fields: [
            "question_type"
        ]
    },
    {
        id: "status-filter",
        label: "All statuses",
        fields: [
            "application_status",
            "manual_review_status",
            "comparison_status",
            "review_status",
            "status",
            "validation_status",
            "reuse_status"
        ]
    },
    {
        id: "flag-filter",
        label: "All flags",
        fields: [
            "flags",
            "draft_flags",
            "quality_flags_before",
            "quality_flags_after",
            "old_flags",
            "new_flags",
            "before_flags",
            "after_flags",
            "proposed_flags",
            "actual_after_flags"
        ]
    }
];


function normalizeSearchText(value) {
    return String(value ?? "")
        .normalize("NFC")
        .toLowerCase()
        .replace(/\s+/gu, " ")
        .trim();
}


function collectSearchValues(value, output) {
    if (value === null || value === undefined) {
        return;
    }

    if (Array.isArray(value)) {
        for (const item of value) {
            collectSearchValues(item, output);
        }

        return;
    }

    if (typeof value === "object") {
        for (const item of Object.values(value)) {
            collectSearchValues(item, output);
        }

        return;
    }

    output.push(String(value));
}


function buildRecordSearchText(record) {
    const values = [];

    collectSearchValues(record, values);

    return normalizeSearchText(
        values.join(" ")
    );
}



function getRecordFilterValues(record, filter) {
    const values = new Set();

    const isFlagFilter =
        filter.id === "flag-filter";

    for (const field of filter.fields) {
        if (!hasOwn(record, field)) {
            continue;
        }

        const value = record[field];

        const items = Array.isArray(value)
            ? value
            : [value];

        for (const item of items) {
            if (typeof item !== "string") {
                continue;
            }

            const parts = isFlagFilter
                ? item.split(";")
                : [item];

            for (const part of parts) {
                const cleaned = part.trim();

                if (cleaned) {
                    values.add(cleaned);
                }
            }
        }
    }

    return [...values];
}


function populateRecordFilter(filter, records) {
    const select = element(filter.id);

    const values = new Set();

    for (const record of records) {
        for (
            const value of
            getRecordFilterValues(record, filter)
        ) {
            values.add(value);
        }
    }

    const sortedValues = [...values].sort(
        (first, second) =>
            first.localeCompare(second)
    );

    select.replaceChildren(
        createOption("", filter.label)
    );

    for (const value of sortedValues) {
        select.appendChild(
            createOption(value, value)
        );
    }

    select.value = "";

    select.disabled = sortedValues.length === 0;
}


function getSelectedPageSize() {
    const value = Number(
        element("page-size-select").value
    );

    return [10, 25, 50, 100].includes(value)
        ? value
        : 25;
}


function isRecordCollectionActive() {
    return Boolean(
        state.dataset &&
        state.category &&
        Array.isArray(
            state.dataset.data[state.category]
        )
    );
}


function initializeRecordControls(records) {
    recordViewState.records = records;

    recordViewState.filteredRecords =
        records.slice();

    recordViewState.searchIndex =
        records.map(buildRecordSearchText);

    recordViewState.page = 1;

    recordViewState.pageSize =
        getSelectedPageSize();

    element("search-input").value = "";

    element("search-input").disabled =
        records.length === 0;

    element("clear-filters-button").disabled =
        records.length === 0;

    for (const filter of RECORD_FILTERS) {
        populateRecordFilter(
            filter,
            records
        );
    }

    setHidden("filter-controls", false);

    setHidden("pagination-controls", false);

    applyRecordFilters();
}


function applyRecordFilters() {
    if (!isRecordCollectionActive()) {
        return;
    }

    const query = normalizeSearchText(
        element("search-input").value
    );

    const searchTerms = query
        ? query.split(" ")
        : [];

    const activeFilters = RECORD_FILTERS
        .map(filter => ({
            filter,
            value: element(filter.id).value
        }))
        .filter(item => item.value !== "");

    recordViewState.filteredRecords =
        recordViewState.records.filter(
            (record, index) => {
                const searchableText =
                    recordViewState.searchIndex[index];

                const matchesSearch =
                    searchTerms.every(
                        term =>
                            searchableText.includes(term)
                    );

                if (!matchesSearch) {
                    return false;
                }

                return activeFilters.every(
                    item =>
                        getRecordFilterValues(
                            record,
                            item.filter
                        ).includes(item.value)
                );
            }
        );

    recordViewState.page = 1;

    renderPaginatedRecords();
}


function renderPaginatedRecords() {
    if (!isRecordCollectionActive()) {
        return;
    }

    const records =
        recordViewState.filteredRecords;

    const totalRecords =
        recordViewState.records.length;

    const matchingRecords =
        records.length;

    const pageSize =
        recordViewState.pageSize;

    const totalPages = Math.ceil(
        matchingRecords / pageSize
    );

    recordViewState.page = Math.max(
        1,
        Math.min(
            recordViewState.page,
            Math.max(1, totalPages)
        )
    );

    const start =
        (recordViewState.page - 1) * pageSize;

    const end = Math.min(
        start + pageSize,
        matchingRecords
    );

    const visibleRecords =
        records.slice(start, end);

    renderRecordTable(visibleRecords);

    setText(
        "record-count",
        `${formatNumber(matchingRecords)} matching ` +
        `records out of ${formatNumber(totalRecords)}`
    );

    if (matchingRecords === 0) {
        setText(
            "empty-records-message",
            totalRecords === 0
                ? "No records available."
                : "No records match the current search and filters."
        );

        setText(
            "page-information",
            "Page 0 of 0 | Showing 0 records"
        );

    } else {
        setText(
            "page-information",
            `Page ${recordViewState.page} of ${totalPages}` +
            ` | Showing ${formatNumber(start + 1)}` +
            `-${formatNumber(end)}` +
            ` of ${formatNumber(matchingRecords)}`
        );
    }

    element("previous-page-button").disabled =
        matchingRecords === 0 ||
        recordViewState.page <= 1;

    element("next-page-button").disabled =
        matchingRecords === 0 ||
        recordViewState.page >= totalPages;

    element("page-size-select").disabled =
        matchingRecords === 0;

    setHidden("pagination-controls", false);
}


function clearRecordFilters() {
    if (!isRecordCollectionActive()) {
        return;
    }

    element("search-input").value = "";

    for (const filter of RECORD_FILTERS) {
        element(filter.id).value = "";
    }

    applyRecordFilters();
}


function changeRecordPage(direction) {
    if (!isRecordCollectionActive()) {
        return;
    }

    const totalPages = Math.ceil(
        recordViewState.filteredRecords.length /
        recordViewState.pageSize
    );

    const nextPage =
        recordViewState.page + direction;

    if (
        nextPage < 1 ||
        nextPage > totalPages
    ) {
        return;
    }

    recordViewState.page = nextPage;

    renderPaginatedRecords();
}


function registerRecordControlEvents() {
    element("search-input").addEventListener(
        "input",
        applyRecordFilters
    );

    for (const filter of RECORD_FILTERS) {
        element(filter.id).addEventListener(
            "change",
            applyRecordFilters
        );
    }

    element("clear-filters-button")
        .addEventListener(
            "click",
            clearRecordFilters
        );

    element("page-size-select")
        .addEventListener(
            "change",
            () => {
                if (!isRecordCollectionActive()) {
                    return;
                }

                recordViewState.pageSize =
                    getSelectedPageSize();

                recordViewState.page = 1;

                renderPaginatedRecords();
            }
        );

    element("previous-page-button")
        .addEventListener(
            "click",
            () => changeRecordPage(-1)
        );

    element("next-page-button")
        .addEventListener(
            "click",
            () => changeRecordPage(1)
        );
}
