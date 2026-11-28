FROM maven:3.10-eclipse-temurin-25 AS build
ARG BUILD_COMMIT=unknown
ARG BUILD_SOURCE_STATE=unknown
WORKDIR /workspace
COPY pom.xml ./
COPY src ./src
COPY contracts ./contracts
RUN mvn -B -ntp -DskipTests -Dbuild.commit="$BUILD_COMMIT" -Dbuild.sourceState="$BUILD_SOURCE_STATE" package

FROM eclipse-temurin:25-jre
WORKDIR /app
COPY --from=build /workspace/target/hackathon-app-0.0.1-SNAPSHOT.jar app.jar
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "app.jar"]
