CREATE TABLE [audit].[not_null_int_batch_summary_batch_id] (
    [batch_id]                VARCHAR (20)    NULL,
    [brand_code]              VARCHAR (10)    NULL,
    [recipe_version]          VARCHAR (10)    NULL,
    [batch_status]            VARCHAR (20)    NULL,
    [brew_date]               DATE            NULL,
    [package_date]            DATE            NULL,
    [tank_id]                 VARCHAR (10)    NULL,
    [planned_volume_bbl]      DECIMAL (9, 2)  NULL,
    [actual_volume_bbl]       DECIMAL (9, 2)  NULL,
    [packaging_runs]          INT             NULL,
    [units_packaged]          INT             NULL,
    [packaged_volume_bbl]     DECIMAL (38, 2) NULL,
    [yield_pct]               DECIMAL (9, 4)  NULL,
    [loss_bbl]                DECIMAL (9, 2)  NULL,
    [ingredient_cost]         DECIMAL (38, 2) NULL,
    [labor_cost]              DECIMAL (38, 2) NULL,
    [overhead_cost]           DECIMAL (38, 2) NULL,
    [packaging_material_cost] DECIMAL (38, 2) NULL,
    [total_cost]              DECIMAL (38, 2) NULL,
    [cost_per_packaged_bbl]   DECIMAL (18, 2) NULL
);


GO