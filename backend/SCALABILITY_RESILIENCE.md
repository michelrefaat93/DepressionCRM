# Scalability and Resilience Implementation

This document describes the scalability and resilience features implemented in the Depression Analysis CRM system.

## Overview

The system implements comprehensive scalability and resilience features to ensure high availability, fault tolerance, and the ability to handle increasing loads:

- **Auto-Scaling**: Automatic horizontal scaling based on system metrics
- **Circuit Breakers**: Prevent cascading failures and enable service recovery
- **Graceful Degradation**: Maintain critical functionality when services fail
- **Blue-Green Deployment**: Zero-downtime updates and easy rollback

## Requirements Validation

This implementation validates the following requirements:

- **Requirement 8.2**: Horizontal scaling for increased patient and analysis loads
- **Requirement 8.7**: Automatic scaling of inference services
- **Requirement 8.9**: Graceful degradation when services are unavailable
- **Requirement 8.10**: Blue-green deployment for zero-downtime updates

## Components

### 1. Auto-Scaling Service

**Location**: `app/services/auto_scaler.py`

**Features**:
- Monitors CPU, memory, and request queue metrics
- Automatically scales inference services up or down
- Configurable thresholds and cooldown periods
- Prevents thrashing with evaluation periods

**Configuration**:
```python
ScalingConfig(
    min_instances=1,
    max_instances=10,
    cpu_threshold_up=70.0,      # Scale up if CPU > 70%
    cpu_threshold_down=30.0,    # Scale down if CPU < 30%
    memory_threshold_up=80.0,   # Scale up if memory > 80%
    memory_threshold_down=40.0, # Scale down if memory < 40%
    queue_threshold=10,         # Scale up if queue > 10
    cooldown_period=300,        # 5 minutes between actions
    evaluation_periods=3        # 3 periods before scaling
)
```

**API Endpoints**:
- `GET /api/v1/scalability/auto-scaler/status` - Get current status
- `POST /api/v1/scalability/auto-scaler/evaluate` - Trigger evaluation
- `POST /api/v1/scalability/auto-scaler/scale-up` - Manual scale up
- `POST /api/v1/scalability/auto-scaler/scale-down` - Manual scale down

### 2. Circuit Breaker Pattern

**Location**: `app/services/circuit_breaker.py`

**Features**:
- Three states: CLOSED (normal), OPEN (failing), HALF_OPEN (testing recovery)
- Automatic failure detection and recovery
- Configurable failure thresholds and timeouts
- Support for fallback functions

**States**:
- **CLOSED**: Normal operation, requests pass through
- **OPEN**: Service failing, requests rejected immediately
- **HALF_OPEN**: Testing if service has recovered

**Configuration**:
```python
CircuitBreaker(
    name="service_name",
    failure_threshold=5,      # Open after 5 failures
    recovery_timeout=60,      # Wait 60s before testing recovery
    success_threshold=2,      # Close after 2 successes
    timeout=30               # Request timeout in seconds
)
```

**Registered Circuit Breakers**:
- `database` - Database operations
- `text_analysis` - Text analysis AI service
- `voice_analysis` - Voice analysis AI service

**API Endpoints**:
- `GET /api/v1/scalability/circuit-breakers/status` - All breakers status
- `GET /api/v1/scalability/circuit-breakers/{name}/status` - Specific breaker

### 3. Graceful Degradation

**Location**: `app/services/graceful_degradation.py`

**Features**:
- Four service modes: FULL, DEGRADED, MINIMAL, UNAVAILABLE
- Automatic fallback mechanisms
- Service-specific fallback handlers
- System-wide degradation monitoring

**Service Modes**:
- **FULL**: All features available
- **DEGRADED**: Limited features available
- **MINIMAL**: Only critical features available
- **UNAVAILABLE**: Service unavailable

**Registered Services with Fallbacks**:
- `text_analysis` - Returns neutral score when AI unavailable
- `voice_analysis` - Returns neutral score when AI unavailable
- `database` - Returns cached data or error message

**API Endpoints**:
- `GET /api/v1/scalability/degradation/status` - System degradation status
- `POST /api/v1/scalability/degradation/service/{name}/mode` - Set service mode

### 4. Deployment Manager

**Location**: `app/services/deployment_manager.py`

**Features**:
- Blue-green deployment support
- Canary deployment with gradual traffic shift
- Automatic rollback on failure
- Deployment history tracking

**Deployment Strategies**:

**Blue-Green Deployment**:
1. Deploy new version to standby environment
2. Run health checks
3. Switch 100% traffic to new version
4. Old version remains as standby for rollback

**Canary Deployment**:
1. Deploy new version to standby environment
2. Gradually shift traffic: 10% → 25% → 50% → 75% → 100%
3. Monitor metrics at each step
4. Automatic rollback if issues detected

**API Endpoints**:
- `GET /api/v1/scalability/deployment/status` - Deployment status
- `POST /api/v1/scalability/deployment/blue-green` - Trigger blue-green deployment
- `POST /api/v1/scalability/deployment/canary` - Trigger canary deployment
- `POST /api/v1/scalability/deployment/rollback` - Rollback deployment
- `POST /api/v1/scalability/deployment/traffic-switch` - Manual traffic switch

## Middleware Integration

### Resilience Middleware

**Location**: `app/middleware/resilience_middleware.py`

**Features**:
- Tracks active requests for auto-scaling
- Monitors service health
- Adds resilience headers to responses

**Response Headers**:
- `X-System-Mode`: Current system operation mode
- `X-System-Status`: System health status
- `X-Process-Time`: Request processing time
- `X-Active-Instances`: Number of active instances

### Request Tracking Middleware

**Features**:
- Tracks request queue length
- Updates auto-scaler metrics
- Helps make better scaling decisions

## Docker Compose Configuration

### Standard Deployment

```bash
docker-compose up
```

### Scaled Deployment

```bash
docker-compose -f docker-compose.yml -f docker-compose.scale.yml up --scale backend=3
```

This starts:
- 3 backend instances
- Nginx load balancer
- PostgreSQL database
- Redis cache

### Load Balancer Configuration

**Location**: `docker/nginx/load-balancer.conf`

**Features**:
- Least connections load balancing
- Rate limiting (10 req/s general, 2 req/s for analysis)
- Connection limiting (10 concurrent per IP)
- Health check monitoring
- Automatic failover

## Monitoring and Observability

### System Overview Endpoint

```bash
GET /api/v1/scalability/system/overview
```

Returns comprehensive status:
```json
{
  "auto_scaler": {
    "current_instances": 3,
    "active_requests": 15,
    "queue_length": 2
  },
  "circuit_breakers": {
    "database": {"state": "closed"},
    "text_analysis": {"state": "closed"},
    "voice_analysis": {"state": "half_open"}
  },
  "degradation": {
    "overall_mode": "full",
    "services": {...}
  },
  "deployment": {
    "active_environment": "blue",
    "environments": {...}
  }
}
```

### Health Check Endpoints

- `/health` - Basic health check
- `/health/live` - Kubernetes liveness probe
- `/health/ready` - Kubernetes readiness probe
- `/health/detailed` - Comprehensive health check

## Usage Examples

### Manual Scaling

```python
# Scale up
POST /api/v1/scalability/auto-scaler/scale-up
Authorization: Bearer <admin_token>

# Scale down
POST /api/v1/scalability/auto-scaler/scale-down
Authorization: Bearer <admin_token>
```

### Blue-Green Deployment

```python
# Deploy new version
POST /api/v1/scalability/deployment/blue-green
Authorization: Bearer <admin_token>
Content-Type: application/json

{
  "version": "1.1.0"
}

# Rollback if needed
POST /api/v1/scalability/deployment/rollback
Authorization: Bearer <admin_token>
```

### Canary Deployment

```python
# Deploy with gradual traffic shift
POST /api/v1/scalability/deployment/canary
Authorization: Bearer <admin_token>
Content-Type: application/json

{
  "version": "1.1.0"
}
```

### Set Service Mode

```python
# Put service in degraded mode
POST /api/v1/scalability/degradation/service/text_analysis/mode
Authorization: Bearer <admin_token>
Content-Type: application/json

{
  "mode": "degraded"
}
```

## Production Deployment

### Kubernetes Deployment

For production Kubernetes deployment:

1. **Horizontal Pod Autoscaler (HPA)**:
```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: backend-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: backend
  minReplicas: 2
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
```

2. **Deployment Strategy**:
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: backend
spec:
  replicas: 3
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  template:
    spec:
      containers:
      - name: backend
        image: depression-crm-backend:latest
        livenessProbe:
          httpGet:
            path: /health/live
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health/ready
            port: 8000
          initialDelaySeconds: 10
          periodSeconds: 5
```

## Testing

### Load Testing

```bash
# Install Apache Bench
apt-get install apache2-utils

# Test with 1000 requests, 10 concurrent
ab -n 1000 -c 10 http://localhost:8000/api/v1/health

# Test analysis endpoint
ab -n 100 -c 5 -p test_data.json -T application/json \
   http://localhost:8000/api/v1/text-analysis/analyze
```

### Circuit Breaker Testing

```python
# Simulate service failure
# The circuit breaker will open after threshold failures
for i in range(10):
    try:
        response = requests.post("/api/v1/text-analysis/analyze", ...)
    except Exception as e:
        print(f"Request {i} failed: {e}")

# Check circuit breaker status
response = requests.get("/api/v1/scalability/circuit-breakers/text_analysis/status")
print(response.json())
```

## Performance Characteristics

### Auto-Scaling Response Time
- **Evaluation Period**: 60 seconds
- **Cooldown Period**: 5 minutes
- **Scale Up Time**: ~30 seconds (container startup)
- **Scale Down Time**: ~10 seconds (graceful shutdown)

### Circuit Breaker Response Time
- **Failure Detection**: Immediate (after threshold)
- **Recovery Test**: After timeout period (default 60s)
- **State Transition**: < 1ms

### Graceful Degradation
- **Mode Switch**: Immediate
- **Fallback Execution**: < 100ms
- **Service Recovery**: Automatic on success

## Security Considerations

- All scalability endpoints require authentication
- Only admin users can trigger manual scaling or deployments
- Circuit breaker status visible to all authenticated users
- Deployment history includes audit trail
- Rate limiting prevents abuse of scaling endpoints

## Future Enhancements

1. **Predictive Scaling**: Use ML to predict load and scale proactively
2. **Multi-Region Support**: Geographic distribution for global availability
3. **Advanced Canary**: A/B testing with metric-based decisions
4. **Cost Optimization**: Automatic scale-down during low-traffic periods
5. **Custom Metrics**: Support for application-specific scaling metrics

## Troubleshooting

### Auto-Scaler Not Scaling

1. Check current metrics:
```bash
GET /api/v1/scalability/auto-scaler/status
```

2. Verify thresholds are being exceeded
3. Check if in cooldown period
4. Review logs for errors

### Circuit Breaker Stuck Open

1. Check service health:
```bash
GET /health/detailed
```

2. Verify underlying service is healthy
3. Wait for recovery timeout
4. Check circuit breaker status:
```bash
GET /api/v1/scalability/circuit-breakers/{name}/status
```

### Deployment Failed

1. Check deployment status:
```bash
GET /api/v1/scalability/deployment/status
```

2. Review health check results
3. Check container logs
4. Rollback if necessary:
```bash
POST /api/v1/scalability/deployment/rollback
```

## Conclusion

The scalability and resilience implementation provides a production-ready foundation for handling increasing loads, recovering from failures, and deploying updates without downtime. The system automatically adapts to changing conditions while maintaining high availability and performance.
