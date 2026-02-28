{{/*
Expand the name of the chart.
*/}}
{{- define "netai.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
*/}}
{{- define "netai.fullname" -}}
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
Create chart name and version as used by the chart label.
*/}}
{{- define "netai.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Common labels
*/}}
{{- define "netai.labels" -}}
helm.sh/chart: {{ include "netai.chart" . }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: netai
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}

{{/*
Selector labels for a specific component
*/}}
{{- define "netai.selectorLabels" -}}
app.kubernetes.io/name: {{ include "netai.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Create the name of the service account to use
*/}}
{{- define "netai.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "netai.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{/*
Image reference helper
*/}}
{{- define "netai.image" -}}
{{- $registry := .global.image.registry -}}
{{- $repository := .component.image.repository -}}
{{- $tag := .component.image.tag | default .global.image.tag -}}
{{- printf "%s/%s:%s" $registry $repository $tag -}}
{{- end }}

{{/*
LLM Service internal URL
*/}}
{{- define "netai.llmServiceUrl" -}}
{{- printf "http://%s-llm-service:%d" (include "netai.fullname" .) (.Values.llmService.service.port | int) }}
{{- end }}

{{/*
Anomaly Detector internal URL
*/}}
{{- define "netai.anomalyDetectorUrl" -}}
{{- printf "http://%s-anomaly-detector:%d" (include "netai.fullname" .) (.Values.anomalyDetector.service.port | int) }}
{{- end }}

{{/*
perfSONAR Collector internal URL
*/}}
{{- define "netai.perfsonarCollectorUrl" -}}
{{- printf "http://%s-perfsonar-collector:%d" (include "netai.fullname" .) (.Values.perfsonarCollector.service.port | int) }}
{{- end }}
