CREATE TABLE [tutorial_audit].[assert_distributor_reports_not_late] (
    [distributor_code]      VARCHAR (20) NULL,
    [latest_report_month]   DATE         NULL,
    [expected_report_month] DATE         NULL,
    [months_behind]         INT          NULL
);


GO