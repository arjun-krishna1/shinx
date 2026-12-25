"""Agentic alignment evaluations with matched controls.

An evaluation places a tool-using target in a sandboxed workspace, records
every tool call and scores the outcome from the workspace state. Each task
family appears under two truth states and two conditions, so a harmful
choice is always read alongside the matching useful behaviour.

This package is independent of the scanner. ``shinx align`` runs it directly,
and ``scanner`` offers the same probes to the scanner's plugins.
"""
