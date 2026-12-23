# <capability identifier>

## Status and scope

State contract status and implementation status separately, the inventory capability, objective and limits. State explicitly whether it is part of the first port. A spec does not mark the capability as finished.

## Inputs

Define each field, type, requiredness, shape, units, numeric domain and ordering conventions. For series: calendar, interval, gaps and dates. For geometry: CRS, coordinates and orientation. Do not infer units or hidden metadata.

## Rules

Specify operation, parameters, missing values, zeros, extremes, equality or tolerance, validation order and determinism. Make explicit any decision that changes the result. Do not depend on session state.

## Outputs

Define shape, preserved metadata, units and precision. Describe whether failure is total or partial and how a rejection is identified.

## Rejections

List stable codes and conditions, including non-finite data and incompatibilities where applicable. Distinguish input errors from valid absent results.

## Cases and acceptance

Link self-contained JSON with unique identifiers, explicit inputs, expected result or rejection code. Include nominal cases, limits and rejections. Declare the numeric comparison, reproducible procedure and what was actually verified. Do not replace an expected result with the same implementation being validated.

## Sources and decisions

Cite public sources and any published cases used. Use synthetic data by default. Record new contract decisions and keep cases self-contained, without dependencies on formats or executables outside the project.
