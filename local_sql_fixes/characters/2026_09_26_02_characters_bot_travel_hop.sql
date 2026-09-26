--
-- Bots (local): measured travel hop times (roadmap item 5's last slice).
--
-- The travel estimator prices a taxi flight and a boat/zeppelin/tram ride from the
-- *core's* own data (the flight graph at 32 yd/s plus each node's Delay, the
-- transport's scheduled arrival timestamps). That is a good estimate, but a real
-- hop is the real hop: every time a bot actually boards and lands, the wall-clock
-- seconds are averaged into this table, and the estimator prefers the measured
-- value for that exact hop from then on (its note says `measured`).
--
--   kind        1 = taxi flight (source/destination = taxi node ids),
--               2 = transit ride (source = the transport's spawn guid, destination
--                   = its gameobject entry, stop_a/stop_b = the dock indexes)
--   seconds     the running average of the measured wall-clock time
--   samples     how many hops it averages
--
-- The key is the hop itself, so a different route or a different transport is a
-- different row; a re-measurement updates the average instead of adding a row.
--
CREATE TABLE IF NOT EXISTS `bot_travel_hop`
(
  `kind`        tinyint unsigned NOT NULL,
  `source`      bigint unsigned  NOT NULL,
  `destination` bigint unsigned  NOT NULL,
  `stop_a`      int unsigned     NOT NULL DEFAULT 0,
  `stop_b`      int unsigned     NOT NULL DEFAULT 0,
  `seconds`     int unsigned     NOT NULL,
  `samples`     int unsigned     NOT NULL DEFAULT 1,
  `updated_at`  timestamp        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`kind`, `source`, `destination`, `stop_a`, `stop_b`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
