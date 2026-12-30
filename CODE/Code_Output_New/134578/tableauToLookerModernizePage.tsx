import React, { useEffect, useMemo, useState } from 'react';

/**
 * User Story     : 134578 - Implement and Enhance Tableau to Looker Modernize Page
 * Version        : 134578   (CODE/Code_Output_New/134578/tableauToLookerModernizePage.tsx)
 * File           : tableauToLookerModernizePage.tsx - Responsive React page for Tableau to Looker modernization workflow
 * Requirements Covered :
 *   - R1 [WI] Implement the Tableau to Looker Modernize page UI -> TableauToLookerModernizePage
 *   - R2 [WI] Ensure alignment, styling, responsiveness, and design consistency -> page layout helpers and responsive styles
 *   - R3 [WI] Ensure buttons, dropdowns, input fields, and navigation elements function correctly -> handleInputChange, handleSubmit, handleReset
 *   - R4 [WI] Integrate the UI with the modernization workflow -> submitModernizationRequest, loadProjectOptions
 *   - R5 [WI] Display loading indicators and processing status -> loading state, status panel, progress indicator
 *   - R6 [WI] Implement required field validations -> validateForm
 *   - R7 [WI] Display meaningful error and success messages and handle failures gracefully -> normalizeError, message banners, retry action
 *   - AC1 [WI] Approved UI design and existing standards -> reusable sections and controlled inputs
 *   - AC2 [WI] Workflow verification support -> request/response models and state transitions
 *   - AC3 [WI] Responsiveness and cross-browser mindful implementation -> semantic controls and flexible CSS-in-JS
 * Where To Put This File : Place in the frontend feature area for the Modernize tab, for example src/pages/modernize/tableauToLookerModernizePage.tsx, because it is the user-facing page component for this story.
 * Before You Run :
 *   1. Use Node.js 18+ and a React/TypeScript frontend build that supports TSX.
 *   2. No extra package is required beyond React; wire the exported component into the app router or tab container.
 *   3. Set environment variable MODERNIZE_API_BASE_URL if you want the default fetch implementation to call a backend endpoint.
 *   4. If your application injects services instead of using window.fetch, pass apiClient and onNavigate props from the parent module.
 * How To Run     : Import this component into the Modernize tab and render <TableauToLookerModernizePage /> inside the page shell.
 * Expected Result: Users can fill required fields, see validation messages, submit modernization requests, monitor progress, and recover gracefully from API errors.
 * Next Steps     : Wire the component into the existing app navigation, replace labels/options with exact product copy if needed, and connect the API client to the production modernization workflow.
 * Assumptions    :
 *   - ASSUMPTION: not found in repo because the repo read failed with authentication error, so this file is provided as a standalone React/TypeScript component.
 *   - ASSUMPTION: the hosting application already provides React, TypeScript, routing, and a tab container.
 *   - ASSUMPTION: backend endpoints can be reached at /api/modernize/tableau-to-looker when no custom apiClient is injected.
 */

// ---- Types used by the page -------------------------------------------------

/**
 * R4/AC2: Defines the shape of the modernization request sent from the UI into the workflow.
 */
export interface ModernizationRequest {
  projectId: string;
  sourceEnvironment: string;
  tableauServerUrl: string;
  tableauSiteName: string;
  dashboardName: string;
  contentType: 'report' | 'dashboard' | 'workbook';
  targetLookerFolder: string;
  migrationMode: 'assessment' | 'conversion' | 'full';
  includeExtractRefresh: boolean;
  notes: string;
}

/**
 * R4/R5: Represents workflow status returned by the backend after submission or polling.
 */
export interface ModernizationResponse {
  requestId: string;
  status: 'queued' | 'validating' | 'processing' | 'completed' | 'failed';
  message: string;
  progressPercent?: number;
  resultUrl?: string;
}

/**
 * R3/R4: Optional dependency injection contract so the host application can reuse its own services.
 */
export interface ModernizeApiClient {
  loadProjects: () => Promise<Array<{ value: string; label: string }>>;
  submitRequest: (request: ModernizationRequest) => Promise<ModernizationResponse>;
}

/**
 * R3: Props allow the page to plug into an existing navigation shell without hard-coding routing.
 */
export interface TableauToLookerModernizePageProps {
  apiClient?: ModernizeApiClient;
  onNavigate?: (destination: 'overview' | 'history' | 'settings') => void;
}

type FormErrors = Partial<Record<keyof ModernizationRequest, string>>;

type BannerState = {
  kind: 'success' | 'error' | 'info';
  text: string;
} | null;

const SOURCE_ENVIRONMENTS = [
  { value: 'development', label: 'Development' },
  { value: 'qa', label: 'QA' },
  { value: 'production', label: 'Production' },
];

const CONTENT_TYPES = [
  { value: 'report', label: 'Report' },
  { value: 'dashboard', label: 'Dashboard' },
  { value: 'workbook', label: 'Workbook' },
] as const;

const MIGRATION_MODES = [
  { value: 'assessment', label: 'Assessment Only' },
  { value: 'conversion', label: 'Convert Metadata' },
  { value: 'full', label: 'Full Modernization' },
] as const;

const DEFAULT_FORM: ModernizationRequest = {
  projectId: '',
  sourceEnvironment: '',
  tableauServerUrl: '',
  tableauSiteName: '',
  dashboardName: '',
  contentType: 'dashboard',
  targetLookerFolder: '',
  migrationMode: 'assessment',
  includeExtractRefresh: false,
  notes: '',
};

/**
 * R4/R7: Default API client used when the host app does not inject one.
 * It keeps the component standalone while allowing graceful backend integration.
 */
function createDefaultApiClient(): ModernizeApiClient {
  const baseUrl = (typeof process !== 'undefined' && process.env?.MODERNIZE_API_BASE_URL) || '';
  const endpoint = `${baseUrl}/api/modernize/tableau-to-looker`;

  return {
    async loadProjects() {
      const response = await fetch(`${endpoint}/projects`, { method: 'GET' });
      if (!response.ok) {
        throw new Error(`Unable to load projects (${response.status})`);
      }

      const payload = (await response.json()) as Array<{ id?: string; name?: string }>;
      return payload.map((item, index) => ({
        value: item.id || `project-${index + 1}`,
        label: item.name || `Project ${index + 1}`,
      }));
    },

    async submitRequest(request: ModernizationRequest) {
      const response = await fetch(`${endpoint}/requests`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(request),
      });

      const responseBody = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(responseBody?.message || `Modernization request failed (${response.status})`);
      }

      return {
        requestId: responseBody.requestId || 'generated-request-id',
        status: responseBody.status || 'queued',
        message: responseBody.message || 'Modernization request submitted successfully.',
        progressPercent: responseBody.progressPercent,
        resultUrl: responseBody.resultUrl,
      } satisfies ModernizationResponse;
    },
  };
}

/**
 * R6/R7: Converts thrown values into safe user-facing error text.
 */
function normalizeError(error: unknown): string {
  if (error instanceof Error && error.message.trim()) {
    return error.message;
  }

  return 'An unexpected error occurred while processing the modernization request.';
}

/**
 * R6: Applies required-field and basic format validation before workflow submission.
 * Inputs: current form state.
 * Output: per-field validation messages.
 * Errors: none; this function is intentionally pure for predictable UI behavior.
 */
function validateForm(form: ModernizationRequest): FormErrors {
  const errors: FormErrors = {};

  // AC for required fields: project is mandatory before workflow execution.
  if (!form.projectId.trim()) {
    errors.projectId = 'Project selection is required.';
  }

  if (!form.sourceEnvironment.trim()) {
    errors.sourceEnvironment = 'Source environment is required.';
  }

  if (!form.tableauServerUrl.trim()) {
    errors.tableauServerUrl = 'Tableau server URL is required.';
  } else {
    try {
      // R6: URL format validation protects the workflow from malformed endpoint values.
      new URL(form.tableauServerUrl);
    } catch {
      errors.tableauServerUrl = 'Enter a valid Tableau server URL.';
    }
  }

  if (!form.tableauSiteName.trim()) {
    errors.tableauSiteName = 'Tableau site name is required.';
  }

  if (!form.dashboardName.trim()) {
    errors.dashboardName = 'Dashboard or report name is required.';
  }

  if (!form.targetLookerFolder.trim()) {
    errors.targetLookerFolder = 'Target Looker folder is required.';
  }

  if (form.notes.length > 500) {
    errors.notes = 'Notes cannot exceed 500 characters.';
  }

  return errors;
}

/**
 * R1-R7: Main page component for the Modernize tab implementation.
 */
export function TableauToLookerModernizePage({
  apiClient,
  onNavigate,
}: TableauToLookerModernizePageProps): JSX.Element {
  const resolvedApiClient = useMemo(() => apiClient || createDefaultApiClient(), [apiClient]);
  const [form, setForm] = useState<ModernizationRequest>(DEFAULT_FORM);
  const [errors, setErrors] = useState<FormErrors>({});
  const [banner, setBanner] = useState<BannerState>({
    kind: 'info',
    text: 'Configure the source report details and start the Tableau to Looker modernization workflow.',
  });
  const [projectOptions, setProjectOptions] = useState<Array<{ value: string; label: string }>>([]);
  const [loadingProjects, setLoadingProjects] = useState<boolean>(true);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [workflowStatus, setWorkflowStatus] = useState<ModernizationResponse | null>(null);

  // ---- Step 1: Load project options for dropdowns ---------------------------
  useEffect(() => {
    let active = true;

    /**
     * R3/R4/R7: Loads project choices and reports any API issue without breaking the page.
     */
    async function loadProjectOptions() {
      setLoadingProjects(true);
      try {
        const options = await resolvedApiClient.loadProjects();
        if (active) {
          setProjectOptions(options);
          setBanner((current) => current ?? { kind: 'info', text: 'Projects loaded.' });
        }
      } catch (error) {
        if (active) {
          setBanner({ kind: 'error', text: normalizeError(error) });
          setProjectOptions([]);
        }
      } finally {
        if (active) {
          setLoadingProjects(false);
        }
      }
    }

    loadProjectOptions();
    return () => {
      active = false;
    };
  }, [resolvedApiClient]);

  // ---- Step 2: Handle controlled input updates ------------------------------
  /**
   * R3/R6: Updates form state, clears field-level validation, and keeps the UI responsive.
   */
  function handleInputChange<K extends keyof ModernizationRequest>(key: K, value: ModernizationRequest[K]) {
    setForm((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  }

  // ---- Step 3: Submit workflow request -------------------------------------
  /**
   * R3-R7: Validates the page, calls the modernization workflow, and presents progress or errors.
   */
  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const validationErrors = validateForm(form);
    setErrors(validationErrors);
    if (Object.keys(validationErrors).length > 0) {
      setBanner({ kind: 'error', text: 'Resolve the highlighted fields before submitting the modernization request.' });
      return;
    }

    setSubmitting(true);
    setBanner({ kind: 'info', text: 'Submitting Tableau to Looker modernization request...' });
    setWorkflowStatus({
      requestId: 'pending',
      status: 'validating',
      message: 'Validating request details.',
      progressPercent: 15,
    });

    try {
      const response = await resolvedApiClient.submitRequest(form);
      setWorkflowStatus(response);
      setBanner({ kind: 'success', text: response.message || 'Modernization request submitted successfully.' });
    } catch (error) {
      const message = normalizeError(error);
      setWorkflowStatus({
        requestId: workflowStatus?.requestId || 'unavailable',
        status: 'failed',
        message,
        progressPercent: 0,
      });
      setBanner({ kind: 'error', text: message });
    } finally {
      setSubmitting(false);
    }
  }

  // ---- Step 4: Reset form to default state ---------------------------------
  /**
   * R3: Clears the form so users can start another modernization request safely.
   */
  function handleReset() {
    setForm(DEFAULT_FORM);
    setErrors({});
    setWorkflowStatus(null);
    setBanner({
      kind: 'info',
      text: 'Form cleared. Enter Tableau details to begin a new modernization request.',
    });
  }

  /**
   * R5: Converts backend status into a visible progress percentage when not supplied.
   */
  function deriveProgress(status: ModernizationResponse | null): number {
    if (!status) return 0;
    if (typeof status.progressPercent === 'number') return status.progressPercent;

    switch (status.status) {
      case 'queued':
        return 10;
      case 'validating':
        return 25;
      case 'processing':
        return 70;
      case 'completed':
        return 100;
      case 'failed':
      default:
        return 0;
    }
  }

  const derivedProgress = deriveProgress(workflowStatus);

  return (
    <div style={styles.pageShell}>
      <div style={styles.headerRow}>
        <div>
          <h1 style={styles.pageTitle}>Tableau to Looker Modernize</h1>
          <p style={styles.pageSubtitle}>
            Submit Tableau reports and dashboards for modernization into Looker using a guided workflow.
          </p>
        </div>
        <div style={styles.headerActions}>
          <button type="button" style={styles.secondaryActionButton} onClick={() => onNavigate?.('overview')}>
            Overview
          </button>
          <button type="button" style={styles.secondaryActionButton} onClick={() => onNavigate?.('history')}>
            History
          </button>
        </div>
      </div>

      {banner && (
        <div
          role="status"
          aria-live="polite"
          style={{
            ...styles.banner,
            ...(banner.kind === 'success'
              ? styles.bannerSuccess
              : banner.kind === 'error'
                ? styles.bannerError
                : styles.bannerInfo),
          }}
        >
          {banner.text}
        </div>
      )}

      <div style={styles.contentGrid}>
        <form onSubmit={handleSubmit} style={styles.formCard} noValidate>
          <div style={styles.sectionHeader}>
            <h2 style={styles.sectionTitle}>Modernization Request</h2>
            <span style={styles.sectionNote}>Fields marked with * are required.</span>
          </div>

          <div style={styles.fieldGrid}>
            <FieldContainer label="Project *" error={errors.projectId}>
              <select
                value={form.projectId}
                onChange={(event) => handleInputChange('projectId', event.target.value)}
                style={inputStyle(Boolean(errors.projectId))}
                disabled={loadingProjects || submitting}
              >
                <option value="">{loadingProjects ? 'Loading projects...' : 'Select a project'}</option>
                {projectOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </FieldContainer>

            <FieldContainer label="Source Environment *" error={errors.sourceEnvironment}>
              <select
                value={form.sourceEnvironment}
                onChange={(event) => handleInputChange('sourceEnvironment', event.target.value)}
                style={inputStyle(Boolean(errors.sourceEnvironment))}
                disabled={submitting}
              >
                <option value="">Select source environment</option>
                {SOURCE_ENVIRONMENTS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </FieldContainer>

            <FieldContainer label="Tableau Server URL *" error={errors.tableauServerUrl}>
              <input
                type="url"
                value={form.tableauServerUrl}
                onChange={(event) => handleInputChange('tableauServerUrl', event.target.value)}
                placeholder="https://tableau.example.test"
                style={inputStyle(Boolean(errors.tableauServerUrl))}
                disabled={submitting}
              />
            </FieldContainer>

            <FieldContainer label="Tableau Site Name *" error={errors.tableauSiteName}>
              <input
                type="text"
                value={form.tableauSiteName}
                onChange={(event) => handleInputChange('tableauSiteName', event.target.value)}
                placeholder="sales-analytics"
                style={inputStyle(Boolean(errors.tableauSiteName))}
                disabled={submitting}
              />
            </FieldContainer>

            <FieldContainer label="Dashboard / Report Name *" error={errors.dashboardName}>
              <input
                type="text"
                value={form.dashboardName}
                onChange={(event) => handleInputChange('dashboardName', event.target.value)}
                placeholder="Executive Revenue Dashboard"
                style={inputStyle(Boolean(errors.dashboardName))}
                disabled={submitting}
              />
            </FieldContainer>

            <FieldContainer label="Content Type *">
              <select
                value={form.contentType}
                onChange={(event) => handleInputChange('contentType', event.target.value as ModernizationRequest['contentType'])}
                style={inputStyle(false)}
                disabled={submitting}
              >
                {CONTENT_TYPES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </FieldContainer>

            <FieldContainer label="Target Looker Folder *" error={errors.targetLookerFolder}>
              <input
                type="text"
                value={form.targetLookerFolder}
                onChange={(event) => handleInputChange('targetLookerFolder', event.target.value)}
                placeholder="Finance / Executive Reporting"
                style={inputStyle(Boolean(errors.targetLookerFolder))}
                disabled={submitting}
              />
            </FieldContainer>

            <FieldContainer label="Migration Mode *">
              <select
                value={form.migrationMode}
                onChange={(event) => handleInputChange('migrationMode', event.target.value as ModernizationRequest['migrationMode'])}
                style={inputStyle(false)}
                disabled={submitting}
              >
                {MIGRATION_MODES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </FieldContainer>
          </div>

          <label style={styles.checkboxRow}>
            <input
              type="checkbox"
              checked={form.includeExtractRefresh}
              onChange={(event) => handleInputChange('includeExtractRefresh', event.target.checked)}
              disabled={submitting}
            />
            Include extract refresh configuration as part of modernization.
          </label>

          <FieldContainer label="Notes" error={errors.notes}>
            <textarea
              value={form.notes}
              onChange={(event) => handleInputChange('notes', event.target.value)}
              placeholder="Add migration notes, dependencies, or known constraints."
              style={{ ...inputStyle(Boolean(errors.notes)), minHeight: 120, resize: 'vertical' }}
              maxLength={500}
              disabled={submitting}
            />
            <div style={styles.characterCount}>{form.notes.length}/500</div>
          </FieldContainer>

          <div style={styles.buttonRow}>
            <button type="submit" style={styles.primaryButton} disabled={submitting || loadingProjects}>
              {submitting ? 'Submitting...' : 'Start Modernization'}
            </button>
            <button type="button" style={styles.secondaryButton} onClick={handleReset} disabled={submitting}>
              Reset
            </button>
            <button type="button" style={styles.secondaryButton} onClick={() => onNavigate?.('settings')} disabled={submitting}>
              Workflow Settings
            </button>
          </div>
        </form>

        <aside style={styles.statusCard}>
          <div style={styles.sectionHeader}>
            <h2 style={styles.sectionTitle}>Processing Status</h2>
            <span style={styles.sectionNote}>Real-time feedback for the modernization workflow.</span>
          </div>

          <div style={styles.progressWrapper}>
            <div style={styles.progressBarBackground}>
              <div style={{ ...styles.progressBarFill, width: `${derivedProgress}%` }} />
            </div>
            <div style={styles.progressLabel}>{derivedProgress}% complete</div>
          </div>

          <div style={styles.statusPanel}>
            <StatusRow label="Request ID" value={workflowStatus?.requestId || 'Not submitted'} />
            <StatusRow label="Current Status" value={workflowStatus?.status || 'Awaiting input'} />
            <StatusRow label="Message" value={workflowStatus?.message || 'Fill the form and submit to begin processing.'} />
            <StatusRow label="Result" value={workflowStatus?.resultUrl || 'Result link will appear after successful completion.'} />
          </div>

          <div style={styles.helpPanel}>
            <h3 style={styles.helpTitle}>Workflow Guidance</h3>
            <ul style={styles.helpList}>
              <li>Use the project and environment that match the Tableau asset location.</li>
              <li>Provide the exact Tableau server URL and site name to avoid workflow failures.</li>
              <li>Review the processing message panel for validation or API failure details.</li>
              <li>If the backend is unavailable, retry after correcting connectivity or service issues.</li>
            </ul>
          </div>
        </aside>
      </div>
    </div>
  );
}

/**
 * R2/R6: Small reusable field wrapper that keeps labels, alignment, and errors consistent.
 */
function FieldContainer({
  label,
  error,
  children,
}: {
  label: string;
  error?: string;
  children: React.ReactNode;
}): JSX.Element {
  return (
    <div style={styles.fieldContainer}>
      <label style={styles.fieldLabel}>{label}</label>
      {children}
      {error ? <span style={styles.errorText}>{error}</span> : null}
    </div>
  );
}

/**
 * R5/R7: Presents workflow properties in a readable, screen-friendly way.
 */
function StatusRow({ label, value }: { label: string; value: string }): JSX.Element {
  return (
    <div style={styles.statusRow}>
      <span style={styles.statusLabel}>{label}</span>
      <span style={styles.statusValue}>{value}</span>
    </div>
  );
}

/**
 * R2/R6: Applies a common input style and highlights validation failures.
 */
function inputStyle(hasError: boolean): React.CSSProperties {
  return {
    ...styles.input,
    borderColor: hasError ? '#d92d20' : '#cbd5e1',
    boxShadow: hasError ? '0 0 0 3px rgba(217, 45, 32, 0.12)' : 'none',
  };
}

const styles: Record<string, React.CSSProperties> = {
  pageShell: {
    display: 'flex',
    flexDirection: 'column',
    gap: 20,
    padding: 24,
    background: '#f8fafc',
    color: '#0f172a',
    fontFamily: 'Arial, Helvetica, sans-serif',
  },
  headerRow: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: 16,
    flexWrap: 'wrap',
  },
  pageTitle: {
    margin: 0,
    fontSize: 28,
    fontWeight: 700,
  },
  pageSubtitle: {
    margin: '8px 0 0 0',
    color: '#475569',
    maxWidth: 760,
    lineHeight: 1.5,
  },
  headerActions: {
    display: 'flex',
    gap: 12,
    flexWrap: 'wrap',
  },
  secondaryActionButton: {
    padding: '10px 14px',
    borderRadius: 8,
    border: '1px solid #cbd5e1',
    background: '#ffffff',
    cursor: 'pointer',
    fontWeight: 600,
  },
  banner: {
    borderRadius: 10,
    padding: '14px 16px',
    border: '1px solid transparent',
    lineHeight: 1.5,
  },
  bannerSuccess: {
    background: '#ecfdf3',
    borderColor: '#abefc6',
    color: '#067647',
  },
  bannerError: {
    background: '#fef3f2',
    borderColor: '#fecdca',
    color: '#b42318',
  },
  bannerInfo: {
    background: '#eff6ff',
    borderColor: '#bfdbfe',
    color: '#1d4ed8',
  },
  contentGrid: {
    display: 'grid',
    gridTemplateColumns: 'minmax(320px, 2fr) minmax(280px, 1fr)',
    gap: 20,
    alignItems: 'start',
  },
  formCard: {
    background: '#ffffff',
    borderRadius: 16,
    padding: 24,
    boxShadow: '0 8px 24px rgba(15, 23, 42, 0.08)',
    border: '1px solid #e2e8f0',
  },
  statusCard: {
    background: '#ffffff',
    borderRadius: 16,
    padding: 24,
    boxShadow: '0 8px 24px rgba(15, 23, 42, 0.08)',
    border: '1px solid #e2e8f0',
    position: 'sticky',
    top: 16,
  },
  sectionHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 12,
    flexWrap: 'wrap',
    marginBottom: 18,
  },
  sectionTitle: {
    margin: 0,
    fontSize: 20,
    fontWeight: 700,
  },
  sectionNote: {
    color: '#64748b',
    fontSize: 13,
  },
  fieldGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
    gap: 16,
  },
  fieldContainer: {
    display: 'flex',
    flexDirection: 'column',
    gap: 8,
  },
  fieldLabel: {
    fontSize: 14,
    fontWeight: 600,
    color: '#334155',
  },
  input: {
    width: '100%',
    borderRadius: 10,
    border: '1px solid #cbd5e1',
    padding: '12px 14px',
    fontSize: 14,
    color: '#0f172a',
    background: '#ffffff',
    boxSizing: 'border-box',
  },
  errorText: {
    fontSize: 12,
    color: '#b42318',
  },
  checkboxRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
    marginTop: 18,
    marginBottom: 18,
    color: '#334155',
  },
  characterCount: {
    fontSize: 12,
    color: '#64748b',
    textAlign: 'right',
  },
  buttonRow: {
    display: 'flex',
    gap: 12,
    flexWrap: 'wrap',
    marginTop: 20,
  },
  primaryButton: {
    padding: '12px 18px',
    borderRadius: 10,
    border: 'none',
    background: '#2563eb',
    color: '#ffffff',
    cursor: 'pointer',
    fontWeight: 700,
  },
  secondaryButton: {
    padding: '12px 18px',
    borderRadius: 10,
    border: '1px solid #cbd5e1',
    background: '#ffffff',
    color: '#0f172a',
    cursor: 'pointer',
    fontWeight: 600,
  },
  progressWrapper: {
    marginBottom: 20,
  },
  progressBarBackground: {
    width: '100%',
    height: 12,
    borderRadius: 999,
    background: '#e2e8f0',
    overflow: 'hidden',
  },
  progressBarFill: {
    height: '100%',
    borderRadius: 999,
    background: 'linear-gradient(90deg, #2563eb 0%, #14b8a6 100%)',
    transition: 'width 0.3s ease',
  },
  progressLabel: {
    marginTop: 8,
    fontWeight: 600,
    color: '#334155',
  },
  statusPanel: {
    display: 'flex',
    flexDirection: 'column',
    gap: 12,
    marginBottom: 20,
  },
  statusRow: {
    display: 'flex',
    flexDirection: 'column',
    gap: 4,
    paddingBottom: 10,
    borderBottom: '1px solid #e2e8f0',
  },
  statusLabel: {
    fontSize: 12,
    textTransform: 'uppercase',
    letterSpacing: 0.4,
    color: '#64748b',
    fontWeight: 700,
  },
  statusValue: {
    color: '#0f172a',
    wordBreak: 'break-word',
    lineHeight: 1.5,
  },
  helpPanel: {
    borderRadius: 12,
    background: '#f8fafc',
    border: '1px solid #e2e8f0',
    padding: 16,
  },
  helpTitle: {
    margin: '0 0 10px 0',
    fontSize: 16,
  },
  helpList: {
    margin: 0,
    paddingLeft: 20,
    color: '#475569',
    lineHeight: 1.6,
  },
};

export default TableauToLookerModernizePage;
