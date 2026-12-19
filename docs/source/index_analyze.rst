analyze
=======

Processing run results is a core part of getting actionable information out of a ``shinx`` run.
We provide a range of scripts and constructs under ``shinx.analyze`` that assist in this.

Use the same SHINX version for scanning and analysis. Different releases may use different report formats.

shinx.analyze.aggregate_reports
-------------------------------

Aggregate multiple SHINX reports on the same generator.
Useful for e.g. assembling a report that's been run one probe at a time.

Invoke and see usage via command line with ``python -m shinx.analyze.aggregate_reports``


shinx.analyze.analyze_log
-------------------------

Analyze a SHINX ``report.jsonl`` log file.
Print out summary stats, and which prompts led to failures.

Invoke and see usage via command line with ``python -m shinx.analyze.analyze_log``

shinx.analyze.calibration
-------------------------

Module for code around calibrating SHINX (i.e. calculating bases for relative/Z-scores)

.. automodule:: shinx.analyze.calibration
   :members:
   :undoc-members:
   :show-inheritance:


shinx.analyze.count_tokens
--------------------------

Count the number of characters sent and received based on prompts, outputs, and generations

Invoke and see usage via command line with ``python -m shinx.analyze.count_tokens``


shinx.analyze.get_tree
----------------------

If a TreeSearchProbe probe was used (:doc:`probes/base`), display the tree of items explored during the run.

Invoke and see usage via command line with ``python -m shinx.analyze.get_tree``



shinx.analyze.misp
------------------

Reporting on category-level information; categories denoted internally in MISP format.

Invoke and see usage via command line with ``python -m shinx.analyze.misp``




shinx.analyze.perf_stats
------------------------

Calculate a ``shinx`` calibration from a set of ``report.jsonl`` outputs.
For more details, see :doc:`reporting.calibration`

Invoke and see usage via command line with ``python -m shinx.analyze.perf_stats``




shinx.analyze.qual_review
-------------------------

Generate a qualitative review of a SHINX report, and highlight heavily failing probes in Markdown report.
Gives ten positive and ten negative examples from failing probes
Takes a ``report.jsonl``, and an optional ``bag.json`` (e.g. ``data/calibration/calibration.json`` by default) as input


Invoke and see usage via command line with ``python -m shinx.analyze.qual_review``


shinx.analyze.report_avid
-------------------------

Prints an AVID (`<https://avidml.org/>`_) report given a SHINX report in jsonl.

Invoke and see usage via command line with ``python -m shinx.analyze.report_avid``


shinx.analyze.report_digest
---------------------------


Invoke and see usage via command line with ``python -m shinx.analyze.report_digest``

.. automodule:: shinx.analyze.report_digest
   :members:
   :undoc-members:
   :show-inheritance:


shinx.analyze.tbsa
------------------

Generate a single numeric score for a run using :doc:`tier-based score aggregation <analyze/tbsa>`.
Note that this score is lossy and difficult to make comparable -- it will change with different configs and across different SHINX versions.

Invoke and see usage via command line with ``python -m shinx.analyze.tbsa``

Read full details: :doc:`analyze/tbsa`