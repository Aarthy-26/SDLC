package com.ascendion.datapowerAI.service;

/*
 * Story ID: 124742
 * Title: Add Database Support for Sculpt App
 * Chosen language: Java — the story is for a backend database feature and the repo content shows a Spring Boot / Maven Java service with ApiResponseGenric, ApiResponseUtil, QueryType, and named-parameter JDBC patterns.
 * What this code does: Adds a single-file Spring-style CRUD service module for Sculpt blueprint persistence with fetch-by-commission-name, insert, update-by-id, and delete-by-id operations using named parameters and JSONB handling.
 * Assumptions:
 * - ASSUMPTION: blueprint-specific entity/DTO/controller/repository classes were not found in the sampled repo content, so they are implemented in this file.
 * - ASSUMPTION: The target table is named sculpt.blueprint. Change BLUEPRINT_TABLE if the configured schema/table differs.
 * - ASSUMPTION: task_description is stored as PostgreSQL jsonb and may be provided as arbitrary JSON-compatible object.
 * - ASSUMPTION: thinking_category is immutable after creation and is intentionally excluded from update SQL.
 * - ASSUMPTION: Database-generated audit timestamps are used by omitting them from insert/update statements.
 */

import com.ascendion.datapowerAI.dto.ApiResponseGenric;
import com.ascendion.datapowerAI.enums.ApiErrorType;
import com.ascendion.datapowerAI.exception.ApiResponseUtil;
import com.ascendion.datapowerAI.exception.BadRequestException;
import com.ascendion.datapowerAI.exception.ResourceNotFoundException;
import com.ascendion.datapowerAI.utility.PreAuthorize;
import com.ascendion.datapowerAI.enums.RoleType;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.responses.ApiResponses;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.postgresql.util.PGobject;
import org.springframework.dao.DataAccessException;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.jdbc.core.namedparam.GeneratedKeyHolder;
import org.springframework.jdbc.core.namedparam.MapSqlParameterSource;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Component;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Types;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/sculpt/blueprints")
@RequiredArgsConstructor
@Slf4j
@Tag(name = "Sculpt Blueprint Database", description = "CRUD operations for Sculpt blueprint records backed by the configured database schema.")
@SecurityRequirement(name = "bearerAuth")
class SculptBlueprintDatabaseSupport {

    private final SculptBlueprintService sculptBlueprintService;

    @Operation(
            summary = "Fetch blueprint records by commission name",
            description = "Retrieves blueprint records filtered by commission_name and includes the generated database id in the response."
    )
    @ApiResponses({
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "200", description = "Blueprints fetched successfully"),
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "400", description = "Invalid request"),
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "404", description = "No blueprint records found"),
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "500", description = "Database operation failed")
    })
    @PreAuthorize(RoleType.APP_VIEWER)
    @GetMapping
    public ResponseEntity<ApiResponseGenric<List<BlueprintResponseDto>>> fetchByCommissionName(
            @Parameter(description = "Commission name used to retrieve blueprint records", required = true)
            @RequestParam("commissionName") String commissionName
    ) {
        return ApiResponseUtil.ok(
                sculptBlueprintService.fetchByCommissionName(commissionName),
                "Blueprint records fetched successfully"
        );
    }

    @Operation(
            summary = "Insert a new blueprint record",
            description = "Creates a new blueprint without explicitly passing the database-generated id."
    )
    @ApiResponses({
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "201", description = "Blueprint created successfully"),
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "400", description = "Invalid request"),
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "500", description = "Database operation failed")
    })
    @PreAuthorize(RoleType.APP_EDITOR)
    @PostMapping
    public ResponseEntity<ApiResponseGenric<BlueprintResponseDto>> create(
            @Valid @RequestBody BlueprintCreateRequestDto request
    ) {
        return ApiResponseUtil.created(
                sculptBlueprintService.create(request),
                "Blueprint record created successfully"
        );
    }

    @Operation(
            summary = "Update an existing blueprint record",
            description = "Updates editable fields of a blueprint by id without modifying thinking_category."
    )
    @ApiResponses({
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "200", description = "Blueprint updated successfully"),
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "400", description = "Invalid request"),
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "404", description = "Blueprint not found"),
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "500", description = "Database operation failed")
    })
    @PreAuthorize(RoleType.APP_EDITOR)
    @PutMapping("/{id}")
    public ResponseEntity<ApiResponseGenric<BlueprintResponseDto>> update(
            @PathVariable("id") Long id,
            @Valid @RequestBody BlueprintUpdateRequestDto request
    ) {
        return ApiResponseUtil.ok(
                sculptBlueprintService.update(id, request),
                "Blueprint record updated successfully"
        );
    }

    @Operation(
            summary = "Delete a blueprint record",
            description = "Deletes a blueprint record by its database-generated primary key id."
    )
    @ApiResponses({
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "200", description = "Blueprint deleted successfully"),
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "404", description = "Blueprint not found"),
            @io.swagger.v3.oas.annotations.responses.ApiResponse(responseCode = "500", description = "Database operation failed")
    })
    @PreAuthorize(RoleType.APP_EDITOR)
    @DeleteMapping("/{id}")
    public ResponseEntity<ApiResponseGenric<Void>> delete(
            @PathVariable("id") Long id
    ) {
        sculptBlueprintService.delete(id);
        return ApiResponseUtil.ok(null, "Blueprint record deleted successfully");
    }
}

@Service
@RequiredArgsConstructor
@Transactional
class SculptBlueprintService {

    private final SculptBlueprintRepository sculptBlueprintRepository;

    public List<BlueprintResponseDto> fetchByCommissionName(String commissionName) {
        if (commissionName == null || commissionName.isBlank()) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "commission_name is required");
        }

        List<BlueprintResponseDto> records = sculptBlueprintRepository.findByCommissionName(commissionName.trim());
        if (records.isEmpty()) {
            throw new ResourceNotFoundException(ApiErrorType.RESOURCE_NOT_FOUND, "No blueprint records found for commission_name: " + commissionName);
        }
        return records;
    }

    public BlueprintResponseDto create(BlueprintCreateRequestDto request) {
        validateCreateRequest(request);
        return sculptBlueprintRepository.insert(request);
    }

    public BlueprintResponseDto update(Long id, BlueprintUpdateRequestDto request) {
        if (id == null || id <= 0L) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "Valid blueprint id is required");
        }
        validateUpdateRequest(request);
        BlueprintResponseDto updated = sculptBlueprintRepository.update(id, request);
        if (updated == null) {
            throw new ResourceNotFoundException(ApiErrorType.RESOURCE_NOT_FOUND, "Blueprint record not found for id: " + id);
        }
        return updated;
    }

    public void delete(Long id) {
        if (id == null || id <= 0L) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "Valid blueprint id is required");
        }
        boolean deleted = sculptBlueprintRepository.deleteById(id);
        if (!deleted) {
            throw new ResourceNotFoundException(ApiErrorType.RESOURCE_NOT_FOUND, "Blueprint record not found for id: " + id);
        }
    }

    private void validateCreateRequest(BlueprintCreateRequestDto request) {
        if (request == null) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "Blueprint create request cannot be null");
        }
        if (request.getCommissionName() == null || request.getCommissionName().isBlank()) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "commission_name is required");
        }
        if (request.getTaskOrder() == null) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "task_order is required");
        }
        if (request.getTaskName() == null || request.getTaskName().isBlank()) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "task_name is required");
        }
        if (request.getThinkingCategory() == null || request.getThinkingCategory().isBlank()) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "thinking_category is required");
        }
    }

    private void validateUpdateRequest(BlueprintUpdateRequestDto request) {
        if (request == null) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "Blueprint update request cannot be null");
        }
        if (request.getCommissionName() == null || request.getCommissionName().isBlank()) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "commission_name is required");
        }
        if (request.getTaskOrder() == null) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "task_order is required");
        }
        if (request.getTaskName() == null || request.getTaskName().isBlank()) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "task_name is required");
        }
    }
}

@Component
@RequiredArgsConstructor
class SculptBlueprintRepository {

    // ASSUMPTION: not found in repo content
    private static final String BLUEPRINT_TABLE = "sculpt.blueprint";

    // ASSUMPTION: not found in repo content
    private static final String FETCH_BY_COMMISSION_SQL = """
            SELECT id,
                   commission_name,
                   task_order,
                   task_name,
                   task_description,
                   human_in_loop,
                   thinking_category
            FROM sculpt.blueprint
            WHERE commission_name = :commissionName
            ORDER BY id
            """;

    // ASSUMPTION: not found in repo content
    private static final String INSERT_SQL = """
            INSERT INTO sculpt.blueprint (
                commission_name,
                task_order,
                task_name,
                task_description,
                human_in_loop,
                thinking_category
            ) VALUES (
                :commissionName,
                :taskOrder,
                :taskName,
                CAST(:taskDescription AS jsonb),
                :humanInLoop,
                :thinkingCategory
            )
            RETURNING id,
                      commission_name,
                      task_order,
                      task_name,
                      task_description,
                      human_in_loop,
                      thinking_category
            """;

    // ASSUMPTION: not found in repo content
    private static final String UPDATE_SQL = """
            UPDATE sculpt.blueprint
            SET commission_name = :commissionName,
                task_order = :taskOrder,
                task_name = :taskName,
                task_description = CAST(:taskDescription AS jsonb),
                human_in_loop = :humanInLoop
            WHERE id = :id
            RETURNING id,
                      commission_name,
                      task_order,
                      task_name,
                      task_description,
                      human_in_loop,
                      thinking_category
            """;

    // ASSUMPTION: not found in repo content
    private static final String DELETE_SQL = "DELETE FROM sculpt.blueprint WHERE id = :id";

    private final NamedParameterJdbcTemplate jdbcTemplate;
    private final ObjectMapper objectMapper;

    private final RowMapper<BlueprintResponseDto> blueprintRowMapper = new BlueprintRowMapper();

    @Transactional(readOnly = true)
    public List<BlueprintResponseDto> findByCommissionName(String commissionName) {
        try {
            return jdbcTemplate.query(
                    FETCH_BY_COMMISSION_SQL,
                    Map.of("commissionName", commissionName),
                    blueprintRowMapper
            );
        } catch (DataAccessException ex) {
            throw new BadRequestException(ApiErrorType.DB_OPERATION_FAILED, "Failed to fetch blueprint records from database");
        }
    }

    public BlueprintResponseDto insert(BlueprintCreateRequestDto request) {
        try {
            MapSqlParameterSource params = new MapSqlParameterSource()
                    .addValue("commissionName", request.getCommissionName())
                    .addValue("taskOrder", request.getTaskOrder())
                    .addValue("taskName", request.getTaskName())
                    .addValue("taskDescription", toJsonString(request.getTaskDescription()), Types.VARCHAR)
                    .addValue("humanInLoop", request.getHumanInLoop())
                    .addValue("thinkingCategory", request.getThinkingCategory());

            return jdbcTemplate.queryForObject(INSERT_SQL, params, blueprintRowMapper);
        } catch (DataAccessException ex) {
            throw new BadRequestException(ApiErrorType.DB_OPERATION_FAILED, "Failed to insert blueprint record");
        }
    }

    public BlueprintResponseDto update(Long id, BlueprintUpdateRequestDto request) {
        try {
            MapSqlParameterSource params = new MapSqlParameterSource()
                    .addValue("id", id)
                    .addValue("commissionName", request.getCommissionName())
                    .addValue("taskOrder", request.getTaskOrder())
                    .addValue("taskName", request.getTaskName())
                    .addValue("taskDescription", toJsonString(request.getTaskDescription()), Types.VARCHAR)
                    .addValue("humanInLoop", request.getHumanInLoop());

            return jdbcTemplate.query(UPDATE_SQL, params, blueprintRowMapper)
                    .stream()
                    .findFirst()
                    .orElse(null);
        } catch (DataAccessException ex) {
            throw new BadRequestException(ApiErrorType.DB_OPERATION_FAILED, "Failed to update blueprint record");
        }
    }

    public boolean deleteById(Long id) {
        try {
            int affectedRows = jdbcTemplate.update(DELETE_SQL, Map.of("id", id));
            return affectedRows > 0;
        } catch (DataAccessException ex) {
            throw new BadRequestException(ApiErrorType.DB_OPERATION_FAILED, "Failed to delete blueprint record");
        }
    }

    private String toJsonString(Object taskDescription) {
        try {
            if (taskDescription == null) {
                return "null";
            }
            if (taskDescription instanceof String text) {
                objectMapper.readTree(text);
                return text;
            }
            return objectMapper.writeValueAsString(taskDescription);
        } catch (JsonProcessingException ex) {
            throw new BadRequestException(ApiErrorType.INVALID_REQUEST, "task_description must be valid JSON");
        }
    }
}

class BlueprintRowMapper implements RowMapper<BlueprintResponseDto> {
    @Override
    public BlueprintResponseDto mapRow(ResultSet rs, int rowNum) throws SQLException {
        return BlueprintResponseDto.builder()
                .id(rs.getLong("id"))
                .commissionName(rs.getString("commission_name"))
                .taskOrder(rs.getInt("task_order"))
                .taskName(rs.getString("task_name"))
                .taskDescription(readJsonColumn(rs, "task_description"))
                .humanInLoop((Boolean) rs.getObject("human_in_loop"))
                .thinkingCategory(rs.getString("thinking_category"))
                .build();
    }

    private Object readJsonColumn(ResultSet rs, String columnName) throws SQLException {
        Object raw = rs.getObject(columnName);
        if (raw instanceof PGobject pgObject) {
            return pgObject.getValue();
        }
        return raw;
    }
}

// ASSUMPTION: not found in repo content
@Data
@NoArgsConstructor
@AllArgsConstructor
@Builder
class BlueprintCreateRequestDto {
    @NotBlank
    private String commissionName;

    @NotNull
    private Integer taskOrder;

    @NotBlank
    private String taskName;

    private Object taskDescription;

    private Boolean humanInLoop;

    @NotBlank
    private String thinkingCategory;
}

// ASSUMPTION: not found in repo content
@Data
@NoArgsConstructor
@AllArgsConstructor
@Builder
class BlueprintUpdateRequestDto {
    @NotBlank
    private String commissionName;

    @NotNull
    private Integer taskOrder;

    @NotBlank
    private String taskName;

    private Object taskDescription;

    private Boolean humanInLoop;
}

// ASSUMPTION: not found in repo content
@Data
@NoArgsConstructor
@AllArgsConstructor
@Builder
class BlueprintResponseDto {
    private Long id;
    private String commissionName;
    private Integer taskOrder;
    private String taskName;
    private Object taskDescription;
    private Boolean humanInLoop;
    private String thinkingCategory;
}
