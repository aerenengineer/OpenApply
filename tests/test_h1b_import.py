from app.database import db
from app.sponsorship.h1b_history import import_employer_dataset


def test_simple_schema_still_uses_fast_path(conn, tmp_path):
    csv_path = tmp_path / "simple.csv"
    csv_path.write_text(
        "company_name,number_of_petitions,recent_petitions,latest_year,confidence,source\n"
        "Acme Robotics Inc,50,10,2024,70,test\n",
        encoding="utf-8",
    )
    summary = import_employer_dataset(conn, csv_path)
    assert summary.source_format.startswith("simple")
    assert summary.employers_updated == 1
    row = db.get_sponsor_history(conn, "Acme Robotics, Inc.")
    assert row["recent_petitions"] == 10


def test_uscis_employer_data_hub_style_is_aggregated_across_years(conn, tmp_path):
    csv_path = tmp_path / "uscis.csv"
    csv_path.write_text(
        "Fiscal Year,Employer,Initial Approval,Initial Denial,Continuing Approval,Continuing Denial\n"
        "2023,Acme Robotics Inc,40,5,20,2\n"
        "2024,Acme Robotics Inc,55,3,25,1\n",
        encoding="utf-8",
    )
    summary = import_employer_dataset(conn, csv_path)
    assert "USCIS" in summary.source_format
    assert summary.rows_processed == 2
    assert summary.employers_updated == 1

    row = db.get_sponsor_history(conn, "Acme Robotics Inc")
    assert row["number_of_petitions"] == 140  # (40+20) + (55+25), denials excluded
    assert row["recent_petitions"] == 80      # 55+25, latest fiscal year only
    assert row["latest_year"] == 2024


def test_dol_lca_style_counts_only_certified_cases(conn, tmp_path):
    csv_path = tmp_path / "lca.csv"
    csv_path.write_text(
        "EMPLOYER_NAME,CASE_STATUS,VISA_CLASS,DECISION_DATE\n"
        "Nimble Robotics,Certified,H-1B,2023-11-20\n"
        "Nimble Robotics,Denied,H-1B,2024-06-10\n"
        "Nimble Robotics,Certified - Withdrawn,H-1B,2024-01-05\n",
        encoding="utf-8",
    )
    summary = import_employer_dataset(conn, csv_path)
    assert "DOL LCA" in summary.source_format

    row = db.get_sponsor_history(conn, "Nimble Robotics")
    assert row["number_of_petitions"] == 2  # denied case excluded
    assert row["latest_year"] == 2024


def test_unrecognized_schema_imports_nothing_with_warning(conn, tmp_path):
    csv_path = tmp_path / "mystery.csv"
    csv_path.write_text("foo,bar\n1,2\n", encoding="utf-8")
    summary = import_employer_dataset(conn, csv_path)
    assert summary.employers_updated == 0
    assert summary.warnings


def test_multiple_employers_aggregated_independently(conn, tmp_path):
    csv_path = tmp_path / "uscis_multi.csv"
    csv_path.write_text(
        "Fiscal Year,Employer,Initial Approval,Continuing Approval\n"
        "2024,Acme Robotics Inc,10,5\n"
        "2024,Nimble Robotics,20,10\n",
        encoding="utf-8",
    )
    summary = import_employer_dataset(conn, csv_path)
    assert summary.employers_updated == 2
    assert db.get_sponsor_history(conn, "Acme Robotics Inc")["number_of_petitions"] == 15
    assert db.get_sponsor_history(conn, "Nimble Robotics")["number_of_petitions"] == 30
