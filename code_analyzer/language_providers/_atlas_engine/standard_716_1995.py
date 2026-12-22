"""Independent 1995 edition adapter with partial typed syntax; semantics pending."""
from .coverage_716_1995 import coverage_ledger
from .hierarchy import SyntaxHierarchy


class Bootstrap1995Hierarchy(SyntaxHierarchy):
    """Expose lexical structure honestly until typed productions are available."""

    def to_dict(self):
        return {**super().to_dict(), "basis": "ieee716_1995_lexical_bootstrap",
                "limitations": ["Lexical nodes only. Typed grammar and semantic analysis are pending."]}


class IEEE1995Backend:
    def extract_subtree(self, artifact, root_id, *, source=None):
        from .subtree_716_1995 import extract_subtree
        return extract_subtree(artifact["standard_typed_ast"], root_id, source=source)

    def program_representation(self, sources):
        from .program_representation_716_1995 import build_program_representation
        return build_program_representation(sources)

    def resolve_sources(self, sources):
        from .cross_file_716_1995 import resolve_cross_file
        return resolve_cross_file(sources)

    def metadata(self, profile):
        return {"id": profile.profile_id, "reference": profile.reference,
                "profile_revision": profile.revision,
                "status": "partial_grammar_infrastructure_not_conformance",
                "precedence_reference": "§2.2",
                "precedence": ["formal syntax", "rules and descriptions",
                               "syntax diagrams", "notes and examples"],
                "limitations": ["Partial source-preserving lexical bootstrap (§§3.2, 15.3)",
                                "Partial boundary, declaration and procedure syntax; other productions pending",
                                "Lossless CST, unit and procedure containment, preambles and partial DECLARE syntax available",
                                "Type compatibility, scope and semantic analysis pending",
                                "No 1989 grammar or control-flow fallback"]}

    def scanner(self, source, options):
        from .lexer_716_1995 import Standard1995Scanner
        return Standard1995Scanner(source, options)

    def inventory(self, profile_id):
        return [{"family": r["rule"], "status": r["status"], "source_evidence": {
            "reference": "IEEE Std 716-1995", "sections": r["section"],
            "formal_line": r["formal_line"], "basis": "rule_locator_only"}}
            for r in coverage_ledger()["rows"]]

    def details(self, parsed, profile_id):
        from .grammar_716_1995 import inspect_grammar
        from .cst_716_1995 import build_cst
        from .typed_ast_716_1995 import build_typed_ast
        from .ast_verification_716_1995 import verify_typed_ast
        from .semantic_verification_716_1995 import verify_semantic_evidence
        from .graph_verification_716_1995 import verify_graphs
        from .reconciliation_716_1995 import reconcile_grammar
        from .symbols_716_1995 import build_symbol_table
        from .scopes_716_1995 import analyze_scopes
        from .types_716_1995 import analyze_types
        from .overview_716_1995 import build_overview
        from .comment_view_716_1995 import comment_records
        from .call_graph_716_1995 import build_call_graph
        from .resources_716_1995 import build_resource_graph
        from .databus_graph_716_1995 import build_databus_graph
        from .timing_events_716_1995 import build_timing_event_graph
        from .data_flow_716_1995 import build_data_flow
        from .signal_dependencies_716_1995 import build_signal_dependencies
        from .control_flow_716_1995 import build_control_flow
        from .semantics_716_1995 import validate_expressions
        grammar = inspect_grammar(parsed)
        cst = build_cst(parsed)
        ast = build_typed_ast(parsed, grammar, cst)
        symbols = build_symbol_table(ast)
        structure = verify_typed_ast(ast, parsed.to_source())
        scopes = analyze_scopes(ast, symbols)
        types = analyze_types(ast, symbols)
        expressions = validate_expressions(ast)
        semantic_verification = verify_semantic_evidence(ast, symbols, scopes, types, expressions, structure)
        control_flow = build_control_flow(ast, parsed)
        signal_dependencies = build_signal_dependencies(ast)
        data_flow = build_data_flow(ast, control_flow)
        timing = build_timing_event_graph(ast, signal_dependencies)
        calls = build_call_graph(ast)
        resources = build_resource_graph(ast)
        databus = build_databus_graph(ast, parsed.to_source())
        graph_verification = verify_graphs(ast, control_flow, data_flow, signal_dependencies,
                                           timing, calls, resources, databus)
        return {"standard_coverage_ledger": coverage_ledger(),
                "standard_formal_grammar": grammar,
                "standard_grammar_reconciliation": reconcile_grammar(grammar),
                "standard_concrete_syntax": cst,
                "standard_typed_ast": ast,
                "standard_ast_verification": structure,
                "standard_semantic_verification": semantic_verification,
                "standard_graph_verification": graph_verification,
                "standard_symbol_table": symbols,
                "standard_scope_analysis": scopes,
                "standard_type_analysis": types,
                "standard_expression_semantics": expressions,
                "standard_control_flow": control_flow,
                "standard_data_flow": data_flow,
                "standard_signal_dependencies": signal_dependencies,
                "standard_timing_event_graph": timing,
                "standard_call_graph": calls,
                "standard_program_overview": build_overview(ast),
                "standard_comment_records": comment_records(cst, parsed.to_source()),
                "standard_resource_graph": resources,
                "standard_databus_graph": databus}, ()

    def project_syntax(self, lexical, evidence):
        from .typed_ast_716_1995 import project_typed_syntax
        return project_typed_syntax(lexical, evidence)

    def graph_evidence(self, evidence):
        return (), ()

    def flow(self, artifact, source_revision):
        return None

    def group_policy(self):
        return "disabled"

    def resolve_group(self, files, *, complete):
        raise ValueError("1995 cross-file resolution is not implemented")
