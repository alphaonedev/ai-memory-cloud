{{- /*
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
*/ -}}

{{/*
Expand the name of the chart.
*/}}
{{- define "ai-memory.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
*/}}
{{- define "ai-memory.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Chart label value.
*/}}
{{- define "ai-memory.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Common labels.
*/}}
{{- define "ai-memory.labels" -}}
helm.sh/chart: {{ include "ai-memory.chart" . }}
{{ include "ai-memory.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
ai-memory.alphaone.dev/config-type: {{ .Values.globalConfigType | quote }}
{{- end }}

{{/*
Selector labels for primary ai-memory workload.
*/}}
{{- define "ai-memory.selectorLabels" -}}
app.kubernetes.io/name: {{ include "ai-memory.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: server
{{- end }}

{{/*
Selector labels for optional curator workload.
*/}}
{{- define "ai-memory.curatorSelectorLabels" -}}
app.kubernetes.io/name: {{ include "ai-memory.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: curator
{{- end }}

{{/*
Selector labels for built-in PG 19 StatefulSet.
*/}}
{{- define "ai-memory.pg19SelectorLabels" -}}
app.kubernetes.io/name: {{ include "ai-memory.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: pg19
{{- end }}

{{/*
ServiceAccount name.
*/}}
{{- define "ai-memory.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "ai-memory.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{/*
Fail-closed immutable OCI image reference for ai-memory.
*/}}
{{- define "ai-memory.image" -}}
{{- if not (hasPrefix "sha256:" .Values.image.digest) -}}
{{- fail "image.digest must be an immutable sha256: digest (mutable tags are forbidden)" -}}
{{- end -}}
{{- if contains ":latest" .Values.image.repository -}}
{{- fail "image.repository must never reference :latest" -}}
{{- end -}}
{{- printf "%s/%s@%s" .Values.global.registryPrefix .Values.image.repository .Values.image.digest -}}
{{- end }}

{{/*
Fail-closed immutable OCI image reference for PostgreSQL 19 + AGE 1.7 + pgvector 1.0.
*/}}
{{- define "ai-memory.pg19Image" -}}
{{- if not (hasPrefix "sha256:" .Values.pg19.image.digest) -}}
{{- fail "pg19.image.digest must be an immutable sha256: digest (mutable tags are forbidden)" -}}
{{- end -}}
{{- if contains ":latest" .Values.pg19.image.repository -}}
{{- fail "pg19.image.repository must never reference :latest" -}}
{{- end -}}
{{- printf "%s/%s@%s" .Values.global.registryPrefix .Values.pg19.image.repository .Values.pg19.image.digest -}}
{{- end }}

{{/*
Boolean helper: true when built-in PG 19 StatefulSet should be rendered.
*/}}
{{- define "ai-memory.pg19BuiltinEnabled" -}}
{{- if and (eq .Values.globalConfigType "enterprise-fed") .Values.pg19.enabled (not .Values.pg19.externalCnpg.enabled) -}}
true
{{- end -}}
{{- end }}

{{/*
Fail-closed chart invariant validation.
*/}}
{{- define "ai-memory.validateValues" -}}
{{- if and (ne .Values.globalConfigType "singleton-cluster") (ne .Values.globalConfigType "enterprise-fed") -}}
{{- fail (printf "Unsupported globalConfigType %q; must be 'singleton-cluster' or 'enterprise-fed'" .Values.globalConfigType) -}}
{{- end -}}
{{- if and (eq .Values.globalConfigType "singleton-cluster") (gt (int .Values.replicaCount) 1) -}}
{{- fail "globalConfigType=singleton-cluster uses SQLite WAL and strictly requires replicaCount=1" -}}
{{- end -}}
{{- if not .Values.secrets.apiKeySecretRef.name -}}
{{- fail "secrets.apiKeySecretRef.name must reference an out-of-band Kubernetes Secret (zero baked secrets)" -}}
{{- end -}}
{{- if not .Values.secrets.runtimeTlsSecretName -}}
{{- fail "secrets.runtimeTlsSecretName must reference an out-of-band runtime leaf TLS Secret" -}}
{{- end -}}
{{- if eq .Values.globalConfigType "enterprise-fed" -}}
{{- if not .Values.secrets.pgUrlSecretRef.name -}}
{{- fail "enterprise-fed requires secrets.pgUrlSecretRef.name (sslmode=verify-full DSN)" -}}
{{- end -}}
{{- if and .Values.pg19.externalCnpg.enabled (not .Values.pg19.externalCnpg.host) -}}
{{- fail "pg19.externalCnpg.enabled=true requires pg19.externalCnpg.host" -}}
{{- end -}}
{{- end -}}
{{- end }}

{{/*
Render hardened PodSecurityContext respecting OpenShift restricted-v2 SCC when openshift.enabled=true.
*/}}
{{- define "ai-memory.podSecurityContext" -}}
{{- $ctx := .ctx -}}
{{- $openshift := .openshift -}}
runAsNonRoot: true
{{- if not $openshift }}
{{- if not (kindIs "invalid" $ctx.runAsUser) }}
runAsUser: {{ $ctx.runAsUser }}
{{- end }}
{{- if not (kindIs "invalid" $ctx.runAsGroup) }}
runAsGroup: {{ $ctx.runAsGroup }}
{{- end }}
{{- if not (kindIs "invalid" $ctx.fsGroup) }}
fsGroup: {{ $ctx.fsGroup }}
{{- end }}
{{- end }}
{{- if $ctx.fsGroupChangePolicy }}
fsGroupChangePolicy: {{ $ctx.fsGroupChangePolicy }}
{{- end }}
seccompProfile:
  type: {{ default "RuntimeDefault" ($ctx.seccompProfile).type }}
{{- if .appArmor }}
{{- if .appArmor.type }}
appArmorProfile:
  type: {{ .appArmor.type }}
  {{- if .appArmor.localhostProfile }}
  localhostProfile: {{ .appArmor.localhostProfile }}
  {{- end }}
{{- end }}
{{- end }}
{{- if .seLinux }}
{{- if gt (len .seLinux) 0 }}
seLinuxOptions:
{{ toYaml .seLinux | indent 2 }}
{{- end }}
{{- end }}
{{- end }}
