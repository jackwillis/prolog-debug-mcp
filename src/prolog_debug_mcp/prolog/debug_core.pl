% Core debugging rules for root cause analysis
% This module provides logical deduction for finding root causes of errors
% based on service dependencies and observed symptoms.

:- module(debug_core, [
    assert_dependency/2,
    assert_error/2,
    retract_dependency/2,
    retract_error/2,
    clear_all/0,
    root_cause/3,
    all_root_causes/2,
    suggest_checks/2,
    has_cycle/1,
    path_to/3,
    get_dependencies/2,
    get_errors/2,
    get_all_services/1,
    impact_analysis/2
]).

% Dynamic predicates for runtime assertion
:- dynamic depends/2.
:- dynamic error/2.

% Assert a dependency relationship
assert_dependency(Service, DependsOn) :-
    (depends(Service, DependsOn) -> true ; assertz(depends(Service, DependsOn))).

% Assert an error/symptom for a service
assert_error(Service, Symptom) :-
    (error(Service, Symptom) -> true ; assertz(error(Service, Symptom))).

% Retract a dependency
retract_dependency(Service, DependsOn) :-
    retractall(depends(Service, DependsOn)).

% Retract an error
retract_error(Service, Symptom) :-
    retractall(error(Service, Symptom)).

% Clear all facts
clear_all :-
    retractall(depends(_, _)),
    retractall(error(_, _)).

% Root cause: error with no deeper dependency errors
% This is a leaf node - the service has an error but none of its dependencies do
root_cause(Service, Symptom, [Service]) :-
    error(Service, Symptom),
    \+ (depends(Service, Dep), error(Dep, _)).

% Root cause: trace through dependencies to find the deepest error
root_cause(Service, Symptom, Path) :-
    error(Service, _),
    depends(Service, Dep),
    error(Dep, _),
    root_cause(Dep, Symptom, DepPath),
    Path = [Service|DepPath].

% Find all root causes for a service
all_root_causes(Service, Causes) :-
    (error(Service, _) ->
        findall(
            _{symptom: S, path: P},
            root_cause(Service, S, P),
            Causes
        )
    ;
        Causes = []
    ).

% Suggest what services to check based on dependencies
suggest_checks(Service, Checks) :-
    findall(Dep, depends(Service, Dep), Checks).

% Cycle detection - check if there's a cycle involving this service
% Uses path_to_visited to avoid infinite recursion
has_cycle(Service) :-
    depends(Service, Next),
    path_to_visited(Next, Service, [Service, Next], _).

% Public path_to/3 - wrapper around path_to_visited
path_to(A, B, Path) :-
    path_to_visited(A, B, [A], Path).

% Internal path finding with visited list to prevent infinite loops
% Base case: direct dependency
path_to_visited(A, B, Visited, Path) :-
    depends(A, B),
    reverse([B|Visited], Path).

% Recursive case: go through intermediate node
path_to_visited(A, B, Visited, Path) :-
    depends(A, Mid),
    Mid \= B,
    \+ member(Mid, Visited),  % Check BEFORE recursing
    path_to_visited(Mid, B, [Mid|Visited], Path).

% Get all dependencies for a service
get_dependencies(Service, Deps) :-
    findall(Dep, depends(Service, Dep), Deps).

% Get all errors for a service
get_errors(Service, Errors) :-
    findall(Symptom, error(Service, Symptom), Errors).

% Get all known services (those that appear in any dependency or error)
get_all_services(Services) :-
    findall(S, (depends(S, _) ; depends(_, S) ; error(S, _)), AllServices),
    sort(AllServices, Services).

% Impact analysis: find all services affected if this service fails
% (i.e., services that directly or indirectly depend on this one)
impact_analysis(Service, Affected) :-
    findall(S, depends_on_transitively(S, Service), AffectedList),
    sort(AffectedList, Affected).

% Helper: S depends on Target directly or transitively
depends_on_transitively(S, Target) :-
    depends(S, Target).
depends_on_transitively(S, Target) :-
    depends(S, Mid),
    depends_on_transitively_visited(Mid, Target, [S, Mid]).

depends_on_transitively_visited(Current, Target, _) :-
    depends(Current, Target).
depends_on_transitively_visited(Current, Target, Visited) :-
    depends(Current, Mid),
    Mid \= Target,
    \+ member(Mid, Visited),
    depends_on_transitively_visited(Mid, Target, [Mid|Visited]).
