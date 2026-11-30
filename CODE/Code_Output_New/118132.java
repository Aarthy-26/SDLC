package com.ascendion.datapowerAI.controller;

import com.ascendion.datapowerAI.dto.ApiResponseGenric;
import com.ascendion.datapowerAI.dto.AavaWrapperResponse;
import com.ascendion.datapowerAI.enums.RoleType;
import com.ascendion.datapowerAI.exception.ApiResponseUtil;
import com.ascendion.datapowerAI.utility.PreAuthorize;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.media.Content;
import io.swagger.v3.oas.annotations.media.Schema;
import io.swagger.v3.oas.annotations.responses.ApiResponse;
import io.swagger.v3.oas.annotations.responses.ApiResponses;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.servlet.http.HttpServletRequest;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Story ID: 118132
 * Title: UI: Implement Widget Documentation and Property Details in the Low-Code App Builder
 * Language: Java — the repo is a Spring Boot Maven backend with controller/service/dto conventions, so this file follows that style.
 * What this code does: Adds a backend endpoint that returns comprehensive widget documentation and widget-specific property details
 * for the low-code app builder, including purpose, supported functionality, properties, options, dependencies, dynamic bindings,
 * events, actions, and usage examples in a consistent response structure.
 * Assumptions: work item fields returned description and acceptance criteria only; no comments/attachments/linked-item details were returned.
 * Assumptions: widget metadata persistence/model was not found in the repo content, so an in-memory catalog/service is included in this file.
 * Assumptions: if integrated into the repo, move this file under src/main/java/com/ascendion/datapowerAI/controller/118132.java or rename to match the main type if desired.
 */
@RestController
@RequestMapping("/api/widgets/documentation")
@RequiredArgsConstructor
@Tag(name = "Widget Documentation", description = "APIs for viewing widget documentation and detailed property definitions in the low-code app builder")
class WidgetDocumentationDetailsController {

    private final WidgetDocumentationDetailsService widgetDocumentationDetailsService = new WidgetDocumentationDetailsService();

    @PreAuthorize(RoleType.USER)
    @GetMapping
    @Operation(
            summary = "Get widget documentation",
            description = "Returns documentation for all widgets or a selected widget, including purpose, properties, defaults, data types, options, bindings, events, actions, examples, and property dependencies."
    )
    @ApiResponses(value = {
            @ApiResponse(responseCode = "200", description = "Widget documentation fetched successfully", content = @Content(mediaType = "application/json", schema = @Schema(implementation = WidgetDocumentationResponse.class))),
            @ApiResponse(responseCode = "401", description = "Unauthorized - Invalid or missing JWT token", content = @Content),
            @ApiResponse(responseCode = "403", description = "Forbidden - Insufficient permissions", content = @Content),
            @ApiResponse(responseCode = "500", description = "Internal server error", content = @Content)
    })
    @SecurityRequirement(name = "Bearer Authentication")
    public ResponseEntity<ApiResponseGenric<WidgetDocumentationResponse>> getWidgetDocumentation(
            @RequestParam(required = false) String widget,
            HttpServletRequest request
    ) {
        WidgetDocumentationResponse response = widgetDocumentationDetailsService.getDocumentation(widget);
        return ApiResponseUtil.ok(response, widget == null || widget.isBlank()
                ? "Widget documentation fetched successfully"
                : "Widget documentation fetched successfully for selected widget");
    }

    @Data
    @Builder
    @NoArgsConstructor
    @AllArgsConstructor
    static class WidgetDocumentationResponse {
        private String formatVersion;
        private String title;
        private String description;
        private Integer widgetCount;
        private List<WidgetDocumentationDto> widgets;
    }

    @Data
    @Builder
    @NoArgsConstructor
    @AllArgsConstructor
    static class WidgetDocumentationDto {
        private UUID id;
        private String widgetKey;
        private String displayName;
        private String category;
        private String purpose;
        private String description;
        private List<String> supportedFunctionality;
        private List<String> actions;
        private List<String> events;
        private List<String> dataBindingCapabilities;
        private List<String> accessibilityNotes;
        private List<ConfigurationExampleDto> usageExamples;
        private List<PropertyDocumentationDto> properties;
        private List<String> maintenanceNotes;
    }

    @Data
    @Builder
    @NoArgsConstructor
    @AllArgsConstructor
    static class PropertyDocumentationDto {
        private String propertyName;
        private String description;
        private String dataType;
        private String defaultValue;
        private Boolean required;
        private List<String> availableOptions;
        private List<String> dependencies;
        private String behavior;
        private List<String> supportedDynamicBindings;
    }

    @Data
    @Builder
    @NoArgsConstructor
    @AllArgsConstructor
    static class ConfigurationExampleDto {
        private String name;
        private String description;
        private Map<String, Object> configuration;
    }

    static class WidgetDocumentationDetailsService {

        public WidgetDocumentationResponse getDocumentation(String widgetKey) {
            List<WidgetDocumentationDto> catalog = buildCatalog();
            List<WidgetDocumentationDto> filtered = catalog;

            if (widgetKey != null && !widgetKey.isBlank()) {
                filtered = catalog.stream()
                        .filter(widget -> widget.getWidgetKey().equalsIgnoreCase(widgetKey)
                                || widget.getDisplayName().equalsIgnoreCase(widgetKey))
                        .toList();
            }

            return WidgetDocumentationResponse.builder()
                    .formatVersion("1.0")
                    .title("Low-Code Widget Documentation")
                    .description("Comprehensive widget documentation including purpose, supported properties, defaults, data types, configuration options, bindings, events, actions, and usage examples.")
                    .widgetCount(filtered.size())
                    .widgets(filtered)
                    .build();
        }

        private List<WidgetDocumentationDto> buildCatalog() {
            List<WidgetDocumentationDto> widgets = new ArrayList<>();
            widgets.add(buildTextInputWidget());
            widgets.add(buildButtonWidget());
            widgets.add(buildTableWidget());
            return widgets;
        }

        private WidgetDocumentationDto buildTextInputWidget() {
            return WidgetDocumentationDto.builder()
                    .id(UUID.fromString("11111111-1111-1111-1111-111111111111"))
                    .widgetKey("text-input")
                    .displayName("Text Input")
                    .category("Form")
                    .purpose("Capture single-line textual user input for forms, filters, search boxes, and parameter entry.")
                    .description("A configurable input field that supports labels, placeholder text, validation-related hints, default values, and dynamic bindings for interactive app-building scenarios.")
                    .supportedFunctionality(Arrays.asList(
                            "Capture plain text values",
                            "Support placeholder and helper text",
                            "Bind values dynamically from page/app state",
                            "Participate in form submission and event flows"
                    ))
                    .actions(Arrays.asList(
                            "setValue",
                            "clearValue",
                            "focus",
                            "disable",
                            "enable"
                    ))
                    .events(Arrays.asList(
                            "onChange",
                            "onFocus",
                            "onBlur",
                            "onSubmit"
                    ))
                    .dataBindingCapabilities(Arrays.asList(
                            "Value can be bound to page variables or query parameters",
                            "Placeholder can be computed using expressions",
                            "Disabled state can be controlled through boolean expressions"
                    ))
                    .accessibilityNotes(Arrays.asList(
                            "Provide a visible label for clarity",
                            "Use helper text to describe expected input",
                            "Do not rely on placeholder text alone as a label"
                    ))
                    .usageExamples(List.of(
                            ConfigurationExampleDto.builder()
                                    .name("Search Field")
                                    .description("Simple text input used to filter table records.")
                                    .configuration(linkedMapOf(
                                            "label", "Search",
                                            "placeholder", "Enter customer name",
                                            "defaultValue", "",
                                            "required", false,
                                            "binding", "{{page.filters.customerName}}"
                                    ))
                                    .build(),
                            ConfigurationExampleDto.builder()
                                    .name("Required Form Field")
                                    .description("Text input used in a create-record form.")
                                    .configuration(linkedMapOf(
                                            "label", "First Name",
                                            "placeholder", "Enter first name",
                                            "defaultValue", "",
                                            "required", true,
                                            "helperText", "This value appears on the profile"
                                    ))
                                    .build()
                    ))
                    .properties(Arrays.asList(
                            property("label", "Display label shown above or beside the field.", "string", "Text Input", true,
                                    List.of(), List.of(), "Helps users understand the field purpose.",
                                    List.of("{{page.title}}", "{{record.displayName}}")),
                            property("placeholder", "Hint text shown when the field has no value.", "string", "", false,
                                    List.of(), List.of(), "Improves usability by suggesting expected input.",
                                    List.of("{{'Search ' + page.entityName}}")),
                            property("defaultValue", "Initial field value before user interaction.", "string", "", false,
                                    List.of(), List.of(), "Pre-populates the input and affects first render state.",
                                    List.of("{{currentUser.name}}", "{{query.defaults.searchText}}")),
                            property("required", "Marks the field as mandatory in the UI configuration.", "boolean", "false", false,
                                    List.of("true", "false"), List.of("If true, validation/help text should explain the requirement."),
                                    "Changes how users interpret the field and whether empty input is acceptable.",
                                    List.of("{{formRules.requireName}}")),
                            property("helperText", "Additional explanatory text displayed near the input.", "string", "", false,
                                    List.of(), List.of(), "Clarifies formatting, rules, or business meaning.",
                                    List.of("{{validationHints.name}}")),
                            property("disabled", "Determines whether the input can be edited.", "boolean", "false", false,
                                    List.of("true", "false"), List.of("Often depends on role, workflow stage, or other field values."),
                                    "Prevents editing when set to true.",
                                    List.of("{{!permissions.canEdit}}", "{{form.mode == 'view'}}"))
                    ))
                    .maintenanceNotes(Arrays.asList(
                            "Keep property definitions aligned with the actual widget schema.",
                            "Update examples whenever new bindings or events are introduced."
                    ))
                    .build();
        }

        private WidgetDocumentationDto buildButtonWidget() {
            return WidgetDocumentationDto.builder()
                    .id(UUID.fromString("22222222-2222-2222-2222-222222222222"))
                    .widgetKey("button")
                    .displayName("Button")
                    .category("Action")
                    .purpose("Trigger user actions such as submit, navigate, refresh, open modal, or execute workflows.")
                    .description("An action-oriented widget that supports labels, visual variants, click handlers, disabled/loading states, and contextual action definitions.")
                    .supportedFunctionality(Arrays.asList(
                            "Trigger actions on click",
                            "Support primary/secondary/destructive styles",
                            "Bind disabled and visibility states dynamically",
                            "Integrate with form submission and navigation flows"
                    ))
                    .actions(Arrays.asList(
                            "submitForm",
                            "runQuery",
                            "navigate",
                            "openModal",
                            "downloadFile"
                    ))
                    .events(Arrays.asList(
                            "onClick"
                    ))
                    .dataBindingCapabilities(Arrays.asList(
                            "Button label can use expressions",
                            "Disabled state can be role- or data-driven",
                            "Visibility can be controlled through conditional expressions"
                    ))
                    .accessibilityNotes(Arrays.asList(
                            "Use clear action-oriented labels",
                            "Do not rely on color alone to communicate button intent",
                            "Preserve visible focus indication for keyboard users"
                    ))
                    .usageExamples(List.of(
                            ConfigurationExampleDto.builder()
                                    .name("Save Button")
                                    .description("Primary action button for saving form data.")
                                    .configuration(linkedMapOf(
                                            "label", "Save",
                                            "variant", "primary",
                                            "action", "submitForm",
                                            "disabled", "{{form.invalid}}"
                                    ))
                                    .build(),
                            ConfigurationExampleDto.builder()
                                    .name("Conditional Navigation Button")
                                    .description("Visible only when the current record exists.")
                                    .configuration(linkedMapOf(
                                            "label", "View Details",
                                            "variant", "secondary",
                                            "action", "navigate",
                                            "visible", "{{record.id != null}}"
                                    ))
                                    .build()
                    ))
                    .properties(Arrays.asList(
                            property("label", "Visible text rendered on the button.", "string", "Button", true,
                                    List.of(), List.of(), "Defines the action label users click.",
                                    List.of("{{form.mode == 'edit' ? 'Update' : 'Create'}}")),
                            property("variant", "Visual style variant for the button.", "string", "primary", false,
                                    List.of("primary", "secondary", "tertiary", "danger"), List.of(),
                                    "Changes emphasis and semantic meaning of the action.",
                                    List.of("{{record.isArchived ? 'danger' : 'primary'}}")),
                            property("action", "Configured action executed on click.", "string", "", true,
                                    List.of("submitForm", "runQuery", "navigate", "openModal", "downloadFile"),
                                    List.of("Additional configuration may be required depending on action type, such as target page, modal id, or query name."),
                                    "Determines what happens when the user clicks the button.",
                                    List.of("{{page.primaryAction}}")),
                            property("disabled", "Determines whether the button is interactive.", "boolean", "false", false,
                                    List.of("true", "false"), List.of("Often linked to validation state or authorization state."),
                                    "Prevents clicks when true.",
                                    List.of("{{form.invalid}}", "{{!permissions.canSubmit}}")),
                            property("visible", "Controls whether the button is rendered.", "boolean", "true", false,
                                    List.of("true", "false"), List.of(),
                                    "Hides or shows the action based on context.",
                                    List.of("{{record.status == 'DRAFT'}}")),
                            property("loading", "Shows a loading state while an action is in progress.", "boolean", "false", false,
                                    List.of("true", "false"), List.of("Typically bound to async action execution state."),
                                    "Communicates in-progress activity and helps prevent duplicate submissions.",
                                    List.of("{{queries.saveCustomer.loading}}"))
                    ))
                    .maintenanceNotes(Arrays.asList(
                            "When new action types are supported, update both action documentation and property dependency descriptions.",
                            "Keep available variant options aligned with the design system."
                    ))
                    .build();
        }

        private WidgetDocumentationDto buildTableWidget() {
            return WidgetDocumentationDto.builder()
                    .id(UUID.fromString("33333333-3333-3333-3333-333333333333"))
                    .widgetKey("table")
                    .displayName("Table")
                    .category("Data Display")
                    .purpose("Display tabular data with configurable columns, data binding, sorting-related options, and row-level actions.")
                    .description("A data presentation widget used to render records from queries or bound collections, with support for configurable columns, empty states, and action-driven interaction patterns.")
                    .supportedFunctionality(Arrays.asList(
                            "Bind rows to query results or page data",
                            "Configure visible columns and labels",
                            "Support row actions and empty-state messaging",
                            "React to selection or row-click events"
                    ))
                    .actions(Arrays.asList(
                            "refreshData",
                            "openRowDetails",
                            "triggerRowAction"
                    ))
                    .events(Arrays.asList(
                            "onRowClick",
                            "onRowSelect",
                            "onRefresh"
                    ))
                    .dataBindingCapabilities(Arrays.asList(
                            "Rows can bind to query results",
                            "Columns can be generated from configured metadata",
                            "Empty state text can be expression-driven"
                    ))
                    .accessibilityNotes(Arrays.asList(
                            "Use meaningful column headers",
                            "Ensure action buttons inside rows have descriptive labels",
                            "Keep dense tables readable with consistent alignment"
                    ))
                    .usageExamples(List.of(
                            ConfigurationExampleDto.builder()
                                    .name("Customer Listing")
                                    .description("Display customers returned from a query.")
                                    .configuration(linkedMapOf(
                                            "dataSource", "{{queries.getCustomers.data}}",
                                            "pageSize", 10,
                                            "emptyStateText", "No customers found",
                                            "columns", List.of("name", "email", "status")
                                    ))
                                    .build(),
                            ConfigurationExampleDto.builder()
                                    .name("Orders Table With Row Action")
                                    .description("A table configured with row-level navigation action.")
                                    .configuration(linkedMapOf(
                                            "dataSource", "{{queries.getOrders.data}}",
                                            "rowAction", "openRowDetails",
                                            "rowActionLabel", "View Order",
                                            "selectable", true
                                    ))
                                    .build()
                    ))
                    .properties(Arrays.asList(
                            property("dataSource", "Collection or query result bound to table rows.", "array<object>", "[]", true,
                                    List.of(), List.of("Must evaluate to a list/array-like result set."),
                                    "Drives the records rendered in the table.",
                                    List.of("{{queries.getCustomers.data}}", "{{page.orderRows}}")),
                            property("columns", "Column configuration used to render table headers and cell values.", "array<object>", "[]", true,
                                    List.of(), List.of("Each column definition should include field mapping and label details."),
                                    "Determines which fields are shown and how they appear.",
                                    List.of("{{page.tableColumns}}")),
                            property("pageSize", "Preferred number of rows displayed per page or batch.", "number", "10", false,
                                    List.of("5", "10", "20", "50"), List.of(),
                                    "Affects data density and paging behavior.",
                                    List.of("{{userPreferences.tablePageSize}}")),
                            property("emptyStateText", "Message displayed when no rows are available.", "string", "No data available", false,
                                    List.of(), List.of(),
                                    "Improves usability by clarifying why the table is empty.",
                                    List.of("{{queries.getOrders.loading ? 'Loading...' : 'No orders available'}}")),
                            property("selectable", "Indicates whether rows can be selected.", "boolean", "false", false,
                                    List.of("true", "false"), List.of("Selection-related events become relevant when enabled."),
                                    "Enables row selection interactions.",
                                    List.of("{{permissions.canBulkEdit}}")),
                            property("rowAction", "Action available for each row.", "string", "", false,
                                    List.of("openRowDetails", "triggerRowAction"),
                                    List.of("If configured, rowActionLabel should also be provided for clarity."),
                                    "Defines contextual behavior per row.",
                                    List.of("{{page.defaultRowAction}}"))
                    ))
                    .maintenanceNotes(Arrays.asList(
                            "Update column/property documentation when table schema capabilities evolve.",
                            "Keep example bindings synchronized with actual query response patterns used in the builder."
                    ))
                    .build();
        }

        private PropertyDocumentationDto property(
                String propertyName,
                String description,
                String dataType,
                String defaultValue,
                Boolean required,
                List<String> availableOptions,
                List<String> dependencies,
                String behavior,
                List<String> supportedDynamicBindings
        ) {
            return PropertyDocumentationDto.builder()
                    .propertyName(propertyName)
                    .description(description)
                    .dataType(dataType)
                    .defaultValue(defaultValue)
                    .required(required)
                    .availableOptions(availableOptions)
                    .dependencies(dependencies)
                    .behavior(behavior)
                    .supportedDynamicBindings(supportedDynamicBindings)
                    .build();
        }

        private Map<String, Object> linkedMapOf(Object... values) {
            Map<String, Object> map = new LinkedHashMap<>();
            for (int index = 0; index < values.length; index += 2) {
                map.put(String.valueOf(values[index]), values[index + 1]);
            }
            return map;
        }
    }
}
