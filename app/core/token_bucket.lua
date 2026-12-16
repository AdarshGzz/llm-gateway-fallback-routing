-- Redis key for the team's token bucket
local key = KEYS[1]

-- Configuration supplied by Python
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])

-- Use Redis server time
local current_time = redis.call("TIME")
local now = tonumber(current_time[1])
    + tonumber(current_time[2]) / 1000000

-- Read existing bucket state
local bucket = redis.call(
    "HMGET",
    key,
    "tokens",
    "last_refill"
)

local tokens = tonumber(bucket[1])
local last_refill = tonumber(bucket[2])

-- Initialize a new bucket
if tokens == nil or last_refill == nil then
    tokens = capacity
    last_refill = now
end

-- Calculate elapsed time
local elapsed = math.max(0, now - last_refill)

-- Refill tokens continuously
tokens = math.min(
    capacity,
    tokens + elapsed * refill_rate
)

-- Check whether one token is available
local allowed = 0

if tokens >= 1 then
    tokens = tokens - 1
    allowed = 1
end

-- Save updated bucket state
redis.call(
    "HSET",
    key,
    "tokens",
    tokens,
    "last_refill",
    now
)

-- Remove inactive buckets after two refill periods
local ttl = math.ceil(
    (capacity / refill_rate) * 2
)

redis.call("EXPIRE", key, ttl)

-- Return decision and remaining whole tokens
return {
    allowed,
    math.floor(tokens)
}