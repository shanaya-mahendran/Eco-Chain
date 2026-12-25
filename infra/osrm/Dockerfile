# Self-hosted OSRM with a Sri Lanka extract. Large build (~1 GB) and several minutes.
# Optional: docker compose --profile osrm up
# Without OSRM the API orders stops by straight-line distance.
FROM osrm/osrm-backend:v5.27.1
WORKDIR /data
ADD https://download.geofabrik.de/asia/sri-lanka-latest.osm.pbf /data/sri-lanka.osm.pbf
RUN osrm-extract -p /opt/car.lua /data/sri-lanka.osm.pbf \
 && osrm-partition /data/sri-lanka.osrm \
 && osrm-customize /data/sri-lanka.osrm \
 && rm -f /data/sri-lanka.osm.pbf
EXPOSE 5000
CMD ["osrm-routed", "--algorithm", "mld", "--max-table-size", "1000", "/data/sri-lanka.osrm"]
