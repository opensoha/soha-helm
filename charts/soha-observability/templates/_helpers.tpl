{{- define "soha-observability.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "soha-observability.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- include "soha-observability.name" . -}}
{{- end -}}
{{- end -}}

{{- define "soha-observability.configMapName" -}}
{{- printf "%s-config" (include "soha-observability.fullname" . | trunc 56 | trimSuffix "-") -}}
{{- end -}}

{{- define "soha-observability.collectorName" -}}
{{- printf "%s-collector" (include "soha-observability.fullname" . | trunc 53 | trimSuffix "-") -}}
{{- end -}}

{{- define "soha-observability.lokiName" -}}
{{- printf "%s-loki" (include "soha-observability.fullname" . | trunc 58 | trimSuffix "-") -}}
{{- end -}}

{{- define "soha-observability.lokiEnabled" -}}
{{- if and (eq .Values.profile "starter") .Values.loki.enabled (has "logs" .Values.collector.signalAllowlist) -}}true{{- end -}}
{{- end -}}

{{- define "soha-observability.memoryLimitMiB" -}}
{{- $mem := trim (default "" (dig "resources" "limits" "memory" "" .Values.collector)) -}}
{{- $mib := 0 -}}
{{- if regexMatch "^[0-9]+Gi$" $mem -}}
{{- $mib = mul (int (trimSuffix "Gi" $mem)) 1024 -}}
{{- else if regexMatch "^[0-9]+Mi$" $mem -}}
{{- $mib = int (trimSuffix "Mi" $mem) -}}
{{- else if regexMatch "^[0-9]+G$" $mem -}}
{{- $mib = div (mul (int (trimSuffix "G" $mem)) 1000) 1 -}}
{{- else if regexMatch "^[0-9]+M$" $mem -}}
{{- $mib = int (trimSuffix "M" $mem) -}}
{{- end -}}
{{- if gt $mib 0 -}}
{{- $limit := div (mul $mib 75) 100 -}}
{{- if lt $limit 64 -}}64{{- else -}}{{ $limit }}{{- end -}}
{{- else -}}
384
{{- end -}}
{{- end -}}

{{- define "soha-observability.labels" -}}
app.kubernetes.io/name: {{ include "soha-observability.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: opensoha
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version | replace "+" "_" }}
{{- end -}}

{{- define "soha-observability.selectorLabels" -}}
app.kubernetes.io/name: {{ include "soha-observability.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "soha-observability.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- default (include "soha-observability.fullname" .) .Values.serviceAccount.name -}}
{{- else -}}
{{- required "serviceAccount.name is required when serviceAccount.create=false" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}

{{- define "soha-observability.lokiEndpoint" -}}
{{- if .Values.collector.destination.endpoint -}}
{{- trimSuffix "/" .Values.collector.destination.endpoint -}}
{{- else -}}
{{- printf "http://%s.%s.svc.cluster.local:3100/otlp" (include "soha-observability.lokiName" .) .Release.Namespace -}}
{{- end -}}
{{- end -}}
