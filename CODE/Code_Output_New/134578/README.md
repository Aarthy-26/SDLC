# 134578 - Implement and Enhance Tableau to Looker Modernize Page

## What This Code Does
This folder contains a React + TypeScript page component for the Modernize tab that lets users submit Tableau reports, dashboards, or workbooks for migration into Looker. The page provides a guided and responsive UI, validates required fields, shows loading and processing status, surfaces success and error messages, and integrates with an existing modernization workflow through an injected API client or a default fetch-based implementation.

## How It Works
1. The `TableauToLookerModernizePage` component renders the Modernize tab user interface.
2. On page load, it calls `loadProjects()` through the injected `apiClient` or the built-in fetch client to populate the project dropdown.
3. Users fill in project, environment, Tableau server, Tableau site, dashboard/report name, target Looker folder, migration mode, and optional notes.
4. The `validateForm()` function checks required fields, URL correctness, and notes length before submission.
5. When the form is submitted, `handleSubmit()` updates the processing panel, sends a modernization request through `submitRequest()`, and shows the workflow result.
6. If the API fails or returns an error, `normalizeError()` converts it into a safe user-facing message and the page remains usable.
7. The right-side status panel displays request progress, status, messages, and result links.

## Files In This Folder
```text
134578/
├── tableauToLookerModernizePage.tsx   # START HERE - Main React page component for Tableau to Looker modernization
└── README.md                          # Documentation for requirements, setup, usage, and placement
```

## Requirement Summary
- R1 [WI] Implement the Tableau to Looker Modernize page according to approved UI design.
  - Mapped to `tableauToLookerModernizePage.tsx -> TableauToLookerModernizePage`
- R2 [WI] Ensure proper alignment, styling, responsiveness, and consistency with existing application design standards.
  - Mapped to `tableauToLookerModernizePage.tsx -> styles, FieldContainer, inputStyle`
- R3 [WI] Ensure all buttons, dropdowns, input fields, and navigation elements function correctly.
  - Mapped to `tableauToLookerModernizePage.tsx -> handleInputChange, handleSubmit, handleReset`
- R4 [WI] Integrate the UI with the existing modernization workflow.
  - Mapped to `tableauToLookerModernizePage.tsx -> createDefaultApiClient, loadProjectOptions, handleSubmit`
- R5 [WI] Display appropriate loading indicators and processing status.
  - Mapped to `tableauToLookerModernizePage.tsx -> loadingProjects state, workflowStatus state, deriveProgress, status panel`
- R6 [WI] Implement required field validations.
  - Mapped to `tableauToLookerModernizePage.tsx -> validateForm`
- R7 [WI] Display meaningful error and success messages.
  - Mapped to `tableauToLookerModernizePage.tsx -> normalizeError, banner state, status panel`
- R8 [WI] Handle API failures and unexpected scenarios gracefully.
  - Mapped to `tableauToLookerModernizePage.tsx -> createDefaultApiClient, normalizeError, handleSubmit, loadProjectOptions`
- AC1 [WI] UI implementation completed with standards-consistent experience.
  - Mapped to `tableauToLookerModernizePage.tsx -> component structure and styles`
- AC2 [WI] Complete modernization workflow supported.
  - Mapped to `tableauToLookerModernizePage.tsx -> request/response interfaces and submission flow`
- AC3 [WI] UI responsiveness and cross-browser compatibility considered.
  - Mapped to `tableauToLookerModernizePage.tsx -> semantic HTML controls, flexible grid layout, simple CSS properties`
- AC4 [WI] Existing functionality remains unaffected.
  - Mapped by keeping the component isolated and injectable through props instead of hard-coded app dependencies.

## Setup
1. Use Node.js 18+ and a frontend application that already supports React and TypeScript TSX files.
2. Place `tableauToLookerModernizePage.tsx` in the Modernize feature/page area of the frontend repository.
3. Register the exported `TableauToLookerModernizePage` component in the Modernize tab route or parent tab container.
4. If using the built-in fetch implementation, set the environment variable `MODERNIZE_API_BASE_URL` to the backend base URL for the modernization service.
5. If your application uses a shared API service, pass an `apiClient` prop implementing `loadProjects()` and `submitRequest()`.
6. No SQL or extra dependency file is required for this deliverable.

## How To Use / Run
From inside the application where this file is placed:
1. Import the page component:
   ```tsx
   import TableauToLookerModernizePage from './tableauToLookerModernizePage';
   ```
2. Render it inside the Modernize tab or route:
   ```tsx
   <TableauToLookerModernizePage />
   ```
3. If you want navigation hooks and shared services:
   ```tsx
   <TableauToLookerModernizePage apiClient={modernizeApiClient} onNavigate={handleModernizeNavigation} />
   ```
4. Expected result: users can choose a project, enter Tableau details, submit the workflow, see loading/progress states, and receive success or failure messages.

## Inputs And Outputs
### Inputs
- `projectId`: selected modernization project identifier
- `sourceEnvironment`: development / qa / production
- `tableauServerUrl`: source Tableau server URL
- `tableauSiteName`: Tableau site/workspace name
- `dashboardName`: report, dashboard, or workbook name
- `contentType`: report / dashboard / workbook
- `targetLookerFolder`: destination folder path in Looker
- `migrationMode`: assessment / conversion / full
- `includeExtractRefresh`: boolean flag
- `notes`: optional free-text notes up to 500 characters

### Outputs
- API request body matching the `ModernizationRequest` interface
- UI status updates shown in the processing panel
- Success or error banner messages
- Optional `resultUrl` displayed after successful workflow completion

## Configuration
- `MODERNIZE_API_BASE_URL`: optional environment variable used by the default API client to prefix `/api/modernize/tableau-to-looker`
- `apiClient` prop: optional injected client to reuse existing frontend service abstractions
- `onNavigate` prop: optional callback for Overview, History, and Workflow Settings navigation actions

## Errors And Troubleshooting
- **Project selection is required**: choose a project before submitting.
- **Source environment is required**: select the environment that contains the Tableau asset.
- **Enter a valid Tableau server URL**: provide a fully qualified URL such as `https://tableau.example.test`.
- **Dashboard or report name is required**: fill the source asset name.
- **Target Looker folder is required**: provide the destination folder.
- **Unable to load projects**: check the backend endpoint, authentication, and network connectivity.
- **Modernization request failed**: inspect the backend message returned by the service and retry after correction.
- **Unexpected error occurred**: verify the API client implementation or browser console for integration issues.

## Where To Place Each File
- `tableauToLookerModernizePage.tsx` -> `src/pages/modernize/tableauToLookerModernizePage.tsx` or the equivalent frontend feature folder in the target project. **NEW**
- `README.md` -> keep alongside the generated file in `CODE/Code_Output_New/134578/README.md` for SDLC review and integration guidance. **NEW**

## Next Steps
1. Map this page into the existing Modernize tab route or tab-switching container.
2. Replace the default fetch client with the application's shared API service if one already exists.
3. Align labels, color tokens, spacing utilities, and reusable controls with the exact frontend design system once the repository is accessible.
4. Add unit and functional tests in the next SDLC stage to verify validation, submission, and error states.
5. If the backend exposes polling, extend the status panel to refresh progress after submission.

## Assumptions
- The Azure DevOps repo could not be read because the provided PAT/repo access failed, so repo-specific file structure and existing reusable components could not be confirmed.
- The application uses React with TypeScript and can host a TSX page component.
- The modernization backend exposes project-loading and request-submission endpoints, or the host app can inject an equivalent client.
- Final visual design tokens may be adjusted during integration to match the live app design system.

## Inputs Used
- Work item: `134578` from `https://dev.azure.com/ascendionava/AAVA/_workitems/edit/134578/`
- Pasted requirement/doc text from the prompt: included and matched with the work item description
- Repo link: `https://dev.azure.com/ascendionava/insights-governance/_git/insights-governance-fe?path=%2F&version=GBAAVA-DEV&_a=contents`
- Repo read status: failed due to authentication/authorization error, so this solution was generated as a standalone frontend component
- No additional document file was attached beyond the text included in the prompt
