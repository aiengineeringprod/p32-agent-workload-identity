// P32 agent workload identity on Azure: a user-assigned managed identity for the broker, Container Apps for the
// API and the UI, and PostgreSQL Flexible Server for metadata, audit and idempotency records.
// The broker's attestation source (Azure Managed Identity through IMDS) and token issuer (Microsoft Entra) are the
// production path. This template has NOT been deployed or validated with `az bicep build` in this build.
targetScope = 'resourceGroup'

@description('Short prefix for resource names. Lowercase letters and digits only.')
param namePrefix string = 'p32wid'

param location string = resourceGroup().location

@description('Container image for the API (built from backend/Dockerfile and pushed to your registry).')
param apiImage string

@description('Container image for the UI (built from frontend/Dockerfile).')
param uiImage string

@description('Token issuer URL. Must match the iss claim the verifiers expect.')
param tokenIssuer string = 'https://broker.example.invalid'

@description('Trust domain for SPIFFE-style IDs.')
param trustDomain string = 'p32.test'

@secure()
@description('Administrator password for PostgreSQL. Supply from a Key Vault reference or a secure pipeline variable.')
param postgresAdminPassword string

var suffix = uniqueString(resourceGroup().id)

resource broker 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${namePrefix}-broker-${suffix}'
  location: location
}

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${namePrefix}-logs-${suffix}'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: '${namePrefix}-env-${suffix}'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

resource postgres 'Microsoft.DBforPostgreSQL/flexibleServers@2023-12-01-preview' = {
  name: '${namePrefix}-pg-${suffix}'
  location: location
  sku: {
    name: 'Standard_B1ms'
    tier: 'Burstable'
  }
  properties: {
    version: '16'
    administratorLogin: 'p32admin'
    administratorLoginPassword: postgresAdminPassword
    storage: { storageSizeGB: 32 }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    network: { publicNetworkAccess: 'Enabled' }
  }
}

resource database 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2023-12-01-preview' = {
  parent: postgres
  name: 'p32'
}

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${namePrefix}-api'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${broker.id}': {} }
  }
  properties: {
    managedEnvironmentId: env.id
    configuration: {
      ingress: { external: false, targetPort: 8000, transport: 'http' }
      secrets: [
        { name: 'database-url', value: 'postgresql+asyncpg://p32admin:${postgresAdminPassword}@${postgres.properties.fullyQualifiedDomainName}:5432/p32?ssl=require' }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          env: [
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'IDENTITY_SOURCE', value: 'azure_managed_identity' }
            { name: 'TOKEN_ISSUER_KIND', value: 'entra_workload' }
            { name: 'TOKEN_ISSUER', value: tokenIssuer }
            { name: 'TRUST_DOMAIN', value: trustDomain }
            { name: 'FAULT_INJECTION', value: 'false' }
            { name: 'AZURE_CLIENT_ID', value: broker.properties.clientId }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 3 }
    }
  }
}

resource ui 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${namePrefix}-ui'
  location: location
  properties: {
    managedEnvironmentId: env.id
    configuration: {
      ingress: { external: true, targetPort: 8080, transport: 'http' }
    }
    template: {
      containers: [
        {
          name: 'ui'
          image: uiImage
          env: [
            { name: 'BACKEND_UPSTREAM', value: 'https://${api.properties.configuration.ingress.fqdn}' }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 2 }
    }
  }
}

output uiUrl string = 'https://${ui.properties.configuration.ingress.fqdn}'
output brokerClientId string = broker.properties.clientId
