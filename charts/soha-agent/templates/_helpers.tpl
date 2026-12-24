{{- define "soha-agent.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "soha-agent.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- include "soha-agent.name" . -}}
{{- end -}}
{{- end -}}

{{- define "soha-agent.secretName" -}}
{{- printf "%s-secrets" (include "soha-agent.fullname" . | trunc 55 | trimSuffix "-") -}}
{{- end -}}

{{- define "soha-agent.configMapName" -}}
{{- printf "%s-config" (include "soha-agent.fullname" . | trunc 56 | trimSuffix "-") -}}
{{- end -}}

{{- define "soha-agent.pvcName" -}}
{{- printf "%s-state" (include "soha-agent.fullname" . | trunc 57 | trimSuffix "-") -}}
{{- end -}}

{{- define "soha-agent.labels" -}}
app.kubernetes.io/name: {{ include "soha-agent.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: opensoha
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version | replace "+" "_" }}
{{- end -}}

{{- define "soha-agent.selectorLabels" -}}
app.kubernetes.io/name: {{ include "soha-agent.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "soha-agent.image" -}}
{{- $tag := default (printf "v%s" (trimPrefix "v" .Chart.AppVersion)) .Values.image.tag -}}
{{- printf "%s:%s" .Values.image.repository $tag -}}
{{- end -}}

{{- define "soha-agent.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- default (include "soha-agent.fullname" .) .Values.serviceAccount.name -}}
{{- else -}}
{{- required "serviceAccount.name is required when serviceAccount.create=false" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}

{{- define "soha-agent.clusterRoleName" -}}
{{- default (include "soha-agent.fullname" .) .Values.rbac.clusterRoleName -}}
{{- end -}}

{{- define "soha-agent.secretValue" -}}
{{- $value := trim (default "" .value) -}}
{{- $existing := trim (default "" .existing) -}}
{{- if $value -}}
{{- $value -}}
{{- else if $existing -}}
{{- $existing -}}
{{- else -}}
{{- randAlphaNum (default 64 .length) -}}
{{- end -}}
{{- end -}}

{{/* Installation presets resolve to the existing explicit runtime allowlist. */}}
{{- define "soha-agent.allowedActions" -}}
{{- $profile := default "auto" .Values.config.security.profile -}}
{{- if eq .Values.mode "outpost" -}}
[]
{{- else if eq $profile "workbench" -}}
{{- .Files.Get "files/workbench-actions.json" -}}
{{- else if eq $profile "read-only" -}}
{{- range .Values.rbac.customResourceRules -}}
{{- range .verbs -}}
{{- if not (has . (list "get" "list" "watch")) -}}
{{- fail "read-only Agent profile cannot grant custom resource mutations" -}}
{{- end -}}
{{- end -}}
{{- end -}}
["platform.custom_resources.list"]
{{- else if or (eq $profile "auto") (eq $profile "custom") -}}
{{- if kindIs "slice" .Values.config.security.allowedActions -}}
{{- .Values.config.security.allowedActions | toJson -}}
{{- else -}}
{{- .Files.Get "files/workbench-actions.json" -}}
{{- end -}}
{{- else -}}
{{- fail "unknown Agent action profile" -}}
{{- end -}}
{{- end -}}
